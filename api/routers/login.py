# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/api/routers/login.py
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
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from ..auth.db import User, get_db
from ..auth.limiter import login_limiter
from ..auth.password import hash_password, is_password_hashed, verify_password
from ..auth.service import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    _build_auth_exception,
    clear_auth_cookie,
    create_access_token,
    get_current_user,
    logout_token,
    oauth2_scheme,
    set_auth_cookie,
)
from ..auth.session_manager import session_manager
from ..routers.notify import manager as notify_manager
from ..schemas.auth import LoginRequest


router = APIRouter(prefix="/login", tags=["login"])
LOCAL_TZ = ZoneInfo("Asia/Shanghai")


def _build_login_payload(user: User, access_token: str, session_id: str | None) -> dict:
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user_id": user.id,
        "username": user.username,
        "name": user.name,
        "company_name": user.company_name,
        "contact_phone": user.contact_phone,
        "account_key": getattr(user, "account_key", None),
        "permission": user.permission,
        "team": user.team,
        "region": user.region,
        "session_id": session_id,
    }


@router.post("/token")
def login_for_access_token(
    request: Request,
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    client_ip = login_limiter.get_client_ip(request)
    device_id = login_limiter.get_device_id(request)

    try:
        login_data = LoginRequest(
            username=form_data.username,
            password=form_data.password,
        )
    except Exception:
        if form_data.username:
            _, lock_msg = login_limiter.record_login_failure(
                username=form_data.username,
                ip=client_ip,
                device_id=device_id,
            )
            if lock_msg:
                raise _build_auth_exception(
                    detail=lock_msg,
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
        raise _build_auth_exception(
            detail="用户名密码错误。",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    passed, error_msg = login_limiter.check_all_limits(
        username=login_data.username,
        ip=client_ip,
        device_id=device_id,
    )
    if not passed:
        raise _build_auth_exception(detail=error_msg or "登录受限")

    user = db.query(User).filter(User.username == login_data.username).first()
    if not user or not verify_password(login_data.password, user.password):
        _, lock_msg = login_limiter.record_login_failure(
            username=login_data.username,
            ip=client_ip,
            device_id=device_id,
        )
        raise _build_auth_exception(detail=lock_msg or "用户名或密码错误。")

    if not is_password_hashed(user.password):
        user.password = hash_password(login_data.password)

    current_time = datetime.now(LOCAL_TZ)
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username, "user_id": user.id, "permission": user.permission},
        expires_delta=access_token_expires,
        iat_time=current_time,
    )
    device_info = f"IP:{client_ip}|Device:{device_id or 'unknown'}"
    old_session, new_session_id = session_manager.create_session(
        user_id=user.id,
        username=user.username,
        permission=user.permission,
        token=access_token,
        device_info=device_info,
    )
    if new_session_id is None:
        raise _build_auth_exception(
            detail="登录失败，请稍后重试",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    login_limiter.clear_login_failure(login_data.username, client_ip, device_id)
    user.last_login_at = current_time
    user.last_used_at = current_time
    db.commit()
    db.refresh(user)

    if old_session:
        notify_manager.send_message_sync(
            user.id,
            {
                "type": "session_kicked",
                "message": "账号在其他设备登录，非本人操作请及时修改密码。",
                "timestamp": current_time.isoformat(),
                "new_device_info": device_info,
                "old_session_id": old_session.get("session_id"),
            },
        )

    set_auth_cookie(response, access_token)
    return _build_login_payload(user, access_token, new_session_id)


@router.get("/me")
def read_users_me(current_user: User = Depends(get_current_user)):
    payload = _build_login_payload(current_user, "", None)
    payload["access_token"] = None
    return payload


@router.post("/logout")
def logout(
    response: Response,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    logout_token(token, db)
    clear_auth_cookie(response)
    return {"success": True, "message": "登出成功"}
