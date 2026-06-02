# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/api/routers/user_management.py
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

from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..auth import User, admin_required, manager_required, set_auth_cookie, user_required
from ..auth.db import get_db
from ..auth.password import hash_password
from ..auth.service import ACCESS_TOKEN_EXPIRE_MINUTES, create_access_token
from ..auth.session_manager import session_manager


LOCAL_TZ = ZoneInfo("Asia/Shanghai")
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 100
ACCOUNT_KEY_LENGTH = 16
ACCOUNT_KEY_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
USER_PROFILE_TEXT_FIELDS = {"company_name", "contact_phone"}
REGION_CODE_MAPPING = {
    "11": "北京市",
    "12": "天津市",
    "13": "河北省",
    "14": "山西省",
    "15": "内蒙古自治区",
    "21": "辽宁省",
    "22": "吉林省",
    "23": "黑龙江省",
    "31": "上海市",
    "32": "江苏省",
    "33": "浙江省",
    "34": "安徽省",
    "35": "福建省",
    "36": "江西省",
    "37": "山东省",
    "41": "河南省",
    "42": "湖北省",
    "43": "湖南省",
    "44": "广东省",
    "4403": "广东省-深圳市",
    "45": "广西壮族自治区",
    "46": "海南省",
    "50": "重庆市",
    "51": "四川省",
    "52": "贵州省",
    "53": "云南省",
    "54": "西藏自治区",
    "61": "陕西省",
    "62": "甘肃省",
    "63": "青海省",
    "64": "宁夏回族自治区",
    "65": "新疆维吾尔自治区",
    "71": "台湾省",
    "81": "香港特别行政区",
    "82": "澳门特别行政区",
}

router = APIRouter(prefix="/user-management", tags=["user-management"])


class UserBase(BaseModel):
    username: str
    name: str
    company_name: str | None = None
    contact_phone: str | None = None
    permission: str
    team: str
    region: list[str]


class UserCreate(UserBase):
    password: str
    region: list[str] | str


class UserUpdate(BaseModel):
    username: str | None = None
    name: str | None = None
    company_name: str | None = None
    contact_phone: str | None = None
    password: str | None = None
    permission: str | None = None
    team: str | None = None
    region: list[str] | str | None = None


class PasswordUpdateRequest(BaseModel):
    new_password: str
    connection_id: str | None = None


class UserResponse(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    password_updated_at: datetime | None = None
    last_login_at: datetime | None = None
    last_used_at: datetime | None = None
    account_key: str | None = None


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


def _normalize_region(region_value: list[str] | str) -> list[str]:
    if isinstance(region_value, list):
        region_list = region_value
    elif isinstance(region_value, str):
        raw = region_value.strip()
        region_list = [raw] if raw else []
    else:
        raise ValueError("region类型错误")

    normalized: list[str] = []
    for item in region_list:
        if item is None:
            continue
        current = str(item).strip()
        if current:
            normalized.append(current)
    return normalized


def _normalize_region_or_400(region_value: list[str] | str) -> list[str]:
    try:
        return _normalize_region(region_value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _validate_password_length(password: str, label: str = "密码") -> None:
    if len(password) < PASSWORD_MIN_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"{label}长度不能少于{PASSWORD_MIN_LENGTH}位",
        )
    if len(password) > PASSWORD_MAX_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"{label}长度不能超过{PASSWORD_MAX_LENGTH}位",
        )


def _set_user_password(user: User, raw_password: str, label: str = "密码") -> None:
    _validate_password_length(raw_password, label=label)
    user.password = hash_password(raw_password)
    user.password_updated_at = _now_local()


def _get_user_or_404(db: Session, user_id: int) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    return user


def _ensure_team_access(current_user: User, db_user: User, detail: str) -> None:
    if current_user.permission != "管理员" and db_user.team != current_user.team:
        raise HTTPException(status_code=403, detail=detail)


def _ensure_manager_cannot_operate_admin(
    current_user: User, db_user: User, detail: str
) -> None:
    if current_user.permission != "管理员" and db_user.permission == "管理员":
        raise HTTPException(status_code=403, detail=detail)


def _generate_account_key_candidate() -> str:
    random_bytes = secrets.token_bytes(ACCOUNT_KEY_LENGTH)
    return "".join(
        ACCOUNT_KEY_ALPHABET[byte % len(ACCOUNT_KEY_ALPHABET)]
        for byte in random_bytes
    )


def _generate_unique_account_key(
    db: Session, *, exclude_user_id: int | None = None, max_attempts: int = 20
) -> str:
    for _ in range(max_attempts):
        candidate = _generate_account_key_candidate()
        query = db.query(User).filter(User.account_key == candidate)
        if exclude_user_id is not None:
            query = query.filter(User.id != exclude_user_id)
        if query.first() is None:
            return candidate
    raise HTTPException(status_code=503, detail="生成 account_key 失败，请稍后重试")


@router.get("/teams", response_model=list[str])
def get_teams(
    current_user: User = Depends(manager_required()),
    db: Session = Depends(get_db),
):
    query = db.query(User.team).distinct()
    if current_user.permission != "管理员":
        query = query.filter(User.team == current_user.team)
    return [row[0] for row in query.all() if row[0]]


@router.get("/users", response_model=list[UserResponse])
def get_users(
    search: str | None = Query(default=None),
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(manager_required()),
    db: Session = Depends(get_db),
):
    query = db.query(User)
    if search:
        query = query.filter(
            (User.username.contains(search))
            | (User.name.contains(search))
            | (User.company_name.contains(search))
            | (User.contact_phone.contains(search))
            | (User.permission.contains(search))
            | (User.team.contains(search))
        )
    if current_user.permission != "管理员":
        query = query.filter(User.team == current_user.team)
    return query.offset(skip).limit(limit).all()


@router.get("/users/{user_id}", response_model=UserResponse)
def get_user_detail(
    user_id: int,
    current_user: User = Depends(manager_required()),
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, user_id)
    _ensure_team_access(current_user, user, "权限不足，无法查看其他团队用户")
    return user


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    user: UserCreate,
    _: User = Depends(admin_required()),
    db: Session = Depends(get_db),
):
    username = _normalize_required_text(user.username, "用户名")
    existing_user = db.query(User).filter(User.username == username).first()
    if existing_user is not None:
        raise HTTPException(status_code=400, detail="用户名已存在")

    _validate_password_length(user.password, label="密码")
    now = _now_local()
    db_user = User(
        username=username,
        password=hash_password(user.password),
        name=_normalize_required_text(user.name, "姓名"),
        company_name=_normalize_optional_text(user.company_name),
        contact_phone=_normalize_optional_text(user.contact_phone),
        permission=_normalize_required_text(user.permission, "权限"),
        team=_normalize_required_text(user.team, "团队"),
        region=_normalize_region_or_400(user.region),
        password_updated_at=now,
        last_login_at=now,
        last_used_at=now,
        account_key=_generate_unique_account_key(db),
    )

    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


@router.put("/users/{user_id}", response_model=UserResponse)
def update_user(
    user_id: int,
    user_update: UserUpdate,
    connection_id: str | None = None,
    current_user: User = Depends(manager_required()),
    db: Session = Depends(get_db),
):
    del connection_id

    db_user = _get_user_or_404(db, user_id)
    is_admin = current_user.permission == "管理员"

    _ensure_team_access(current_user, db_user, "权限不足，无法修改其他团队用户")
    _ensure_manager_cannot_operate_admin(
        current_user, db_user, "权限不足，无法修改管理员账户"
    )

    update_data = user_update.model_dump(exclude_unset=True)
    if "username" in update_data and update_data["username"] is not None:
        username = _normalize_required_text(update_data["username"], "用户名")
        existing = (
            db.query(User)
            .filter(User.username == username, User.id != user_id)
            .first()
        )
        if existing is not None:
            raise HTTPException(status_code=400, detail="用户名已存在")
        update_data["username"] = username

    if not is_admin:
        allowed_fields = {
            "username",
            "password",
            "name",
            "company_name",
            "contact_phone",
        }
        update_data = {key: value for key, value in update_data.items() if key in allowed_fields}

    password_changed = False
    if "password" in update_data and update_data["password"] is not None:
        _set_user_password(db_user, update_data.pop("password"), label="密码")
        password_changed = True

    for field, value in update_data.items():
        if field == "region" and value is not None:
            value = _normalize_region_or_400(value)
        elif field in USER_PROFILE_TEXT_FIELDS:
            value = _normalize_optional_text(value)
        elif field in {"name", "permission", "team"} and value is not None:
            value = _normalize_required_text(value, field)
        setattr(db_user, field, value)

    if password_changed and db_user.id != current_user.id:
        db_user.account_key = _generate_unique_account_key(db, exclude_user_id=db_user.id)

    db.commit()
    db.refresh(db_user)
    return db_user


@router.put("/users/{user_id}/password")
def update_password(
    response: Response,
    user_id: int,
    password_update: PasswordUpdateRequest,
    current_user: User = Depends(manager_required()),
    db: Session = Depends(get_db),
):
    del password_update.connection_id

    db_user = _get_user_or_404(db, user_id)
    _ensure_team_access(current_user, db_user, "权限不足，无法修改其他团队用户密码")
    _ensure_manager_cannot_operate_admin(
        current_user, db_user, "权限不足，无法重置管理员密码"
    )

    _set_user_password(db_user, password_update.new_password, label="新密码")
    if db_user.id != current_user.id:
        db_user.account_key = _generate_unique_account_key(db, exclude_user_id=db_user.id)

    db.commit()
    db.refresh(db_user)

    if db_user.id == current_user.id:
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        new_access_token = create_access_token(
            data={
                "sub": db_user.username,
                "user_id": db_user.id,
                "permission": db_user.permission,
            },
            expires_delta=access_token_expires,
        )
        if not session_manager.refresh_session_token(
            db_user.id,
            db_user.username,
            db_user.permission,
            new_access_token,
        ):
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

    return {"message": "密码修改成功"}


@router.delete("/users/{user_id}")
def delete_user(
    user_id: int,
    connection_id: str | None = None,
    current_user: User = Depends(admin_required()),
    db: Session = Depends(get_db),
):
    del connection_id

    db_user = _get_user_or_404(db, user_id)
    if db_user.id == current_user.id:
        raise HTTPException(status_code=400, detail="不能删除自己")

    db.delete(db_user)
    db.commit()
    session_manager.revoke_session(db_user.id, db_user.permission)
    return {"message": "用户删除成功"}


@router.get("/region-codes")
def get_region_codes(_: User = Depends(user_required())):
    return REGION_CODE_MAPPING
