# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/api/routers/header.py
# GitHub: https://github.com/NanmiCoder
# Licensed under NON-COMMERCIAL LEARNING LICENSE 1.1
#
# 声明：本代码仅供学习和研究目的使用。使用者应遵守以下原则：
# 1. 不得用于任何商业用途。
# 2. 使用时应遵守目标平台的使用条款和robots.txt规则。
# 3. 不得进行大规模爬取或对平台造成运营干扰。
# 4. 应合理控制请求频率，避免给目标平台带来不必要的负担。
# 5. 不得用于任何非法或不当的用途。
#
# 详细许可条款请参阅项目根目录下的LICENSE文件。
# 使用本代码即表示您同意遵守上述原则和LICENSE中的所有条款。

from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session
from zoneinfo import ZoneInfo

from ..auth import User, set_auth_cookie, user_required
from ..auth.db import get_db
from ..auth.password import hash_password, verify_password
from ..auth.service import ACCESS_TOKEN_EXPIRE_MINUTES, create_access_token
from ..auth.session_manager import session_manager
from ..routers.notify import manager as notify_manager
from ..schemas.auth import ChangePasswordRequest, ProfileUpdateRequest


LOCAL_TZ = ZoneInfo("Asia/Shanghai")
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 100
router = APIRouter(prefix="/header", tags=["header"])


def _now_local() -> datetime:
    return datetime.now(LOCAL_TZ)


def _normalize_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None


def _normalize_required_text(value: str, field_label: str) -> str:
    normalized = str(value).strip()
    if not normalized:
        raise HTTPException(status_code=400, detail=f"{field_label}不能为空")
    return normalized


def _get_region_payload(current_user: User) -> tuple[list[str], list[str]]:
    raw_regions = list(current_user.region or [])
    if "all" in raw_regions:
        return [], []
    region_partitions = [
        region if str(region).startswith("region_") else f"region_{region}"
        for region in raw_regions
    ]
    return raw_regions, region_partitions


def _build_user_info_payload(current_user: User) -> dict[str, Any]:
    regions, region_partitions = _get_region_payload(current_user)
    return {
        "user_id": current_user.id,
        "username": current_user.username,
        "name": current_user.name,
        "company_name": current_user.company_name,
        "contact_phone": current_user.contact_phone,
        "account_key": getattr(current_user, "account_key", None),
        "permission": current_user.permission,
        "userType": current_user.permission,
        "team": current_user.team,
        "region": current_user.region,
        "regions": regions,
        "region_partitions": region_partitions,
    }


def _ensure_password_length(new_password: str) -> None:
    if len(new_password) < PASSWORD_MIN_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"新密码长度不能少于{PASSWORD_MIN_LENGTH}位",
        )
    if len(new_password) > PASSWORD_MAX_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"新密码长度不能超过{PASSWORD_MAX_LENGTH}位",
        )


def _validate_account_key(
    db: Session,
    account_key: str | None,
    *,
    exclude_user_id: int | None,
) -> str | None:
    normalized = _normalize_optional_text(account_key)
    if normalized is None:
        return None

    existing_user = db.query(User).filter(User.account_key == normalized).first()
    if existing_user and existing_user.id != exclude_user_id:
        raise HTTPException(status_code=400, detail="account_key 已被其他用户占用")
    return normalized


@router.get("/user-info")
def get_user_info(current_user: User = Depends(user_required())):
    return _build_user_info_payload(current_user)


@router.put("/profile")
def update_profile(
    request: ProfileUpdateRequest,
    current_user: User = Depends(user_required()),
    db: Session = Depends(get_db),
):
    current_user.name = _normalize_required_text(request.name, "姓名")
    current_user.company_name = _normalize_optional_text(request.company_name)
    current_user.contact_phone = _normalize_optional_text(request.contact_phone)
    current_user.account_key = _validate_account_key(
        db,
        request.account_key,
        exclude_user_id=current_user.id,
    )
    db.commit()
    db.refresh(current_user)
    return _build_user_info_payload(current_user)


@router.post("/change-password")
def change_password(
    response: Response,
    request: ChangePasswordRequest,
    current_user: User = Depends(user_required()),
    db: Session = Depends(get_db),
):
    if request.new_password != request.confirm_password:
        raise HTTPException(status_code=400, detail="新密码和确认密码不一致")
    if not verify_password(request.current_password, current_user.password):
        raise HTTPException(status_code=400, detail="当前密码错误")

    _ensure_password_length(request.new_password)
    current_user.password = hash_password(request.new_password)
    current_user.password_updated_at = _now_local()
    db.commit()
    db.refresh(current_user)

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    new_access_token = create_access_token(
        data={
            "sub": current_user.username,
            "user_id": current_user.id,
            "permission": current_user.permission,
        },
        expires_delta=access_token_expires,
    )

    session_synced = session_manager.refresh_session_token(
        current_user.id,
        current_user.username,
        current_user.permission,
        new_access_token,
    )

    notify_manager.send_message_sync(
        current_user.id,
        {
            "type": "token_expired",
            "message": "账号密码被修改，非本人操作请联系管理员",
            "timestamp": _now_local().isoformat(),
        },
        exclude_connection_id=request.connection_id,
    )

    if not session_synced:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="密码修改成功，请重新登录",
        )

    set_auth_cookie(response, new_access_token)
    return {
        "message": "密码修改成功",
        "access_token": new_access_token,
        "token_type": "bearer",
    }
