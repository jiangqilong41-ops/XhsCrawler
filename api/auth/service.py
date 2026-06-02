# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/api/auth/service.py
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

from datetime import datetime, timedelta
from threading import Lock
from typing import Any, Optional

from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from zoneinfo import ZoneInfo

from .db import TokenBlacklist, User, get_db
from .jwt_helper import JWTError, jwt
from .session_manager import session_manager
from .settings import get_auth_settings


LOCAL_TZ = ZoneInfo("Asia/Shanghai")
ALGORITHM = "HS256"
ACCESS_TOKEN_HARD_EXPIRE_DAYS = 7
ACCESS_TOKEN_EXPIRE_MINUTES = ACCESS_TOKEN_HARD_EXPIRE_DAYS * 24 * 60
USER_ACTIVITY_EXPIRE_DAYS = 3
USER_ACTIVITY_EXPIRE_SECONDS = USER_ACTIVITY_EXPIRE_DAYS * 24 * 3600
AUTH_COOKIE_PATH = "/"
oauth2_scheme_header = OAuth2PasswordBearer(
    tokenUrl="/api/login/token",
    auto_error=False,
)

_memory_blacklisted_tokens: dict[str, datetime] = {}
_blacklist_lock = Lock()


def _require_jwt_secret_key() -> str:
    secret_key = get_auth_settings().jwt_secret_key
    if not secret_key:
        raise RuntimeError("JWT_SECRET_KEY 未配置，无法启动 WebUI 登录功能。")
    return secret_key


def _now_local() -> datetime:
    return datetime.now(LOCAL_TZ)


def _normalize_local_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=LOCAL_TZ)
    return value.astimezone(LOCAL_TZ)


def _build_auth_exception(
    detail: str = "无法验证凭据",
    status_code: int = status.HTTP_401_UNAUTHORIZED,
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _get_auth_cookie_config() -> tuple[str, bool, str, str | None]:
    settings = get_auth_settings()
    same_site = settings.auth_cookie_samesite
    secure = settings.auth_cookie_secure or same_site == "none"
    return settings.auth_cookie_name, secure, same_site, settings.auth_cookie_domain


def set_auth_cookie(response: Response, token: str) -> None:
    cookie_name, secure, same_site, domain = _get_auth_cookie_config()
    cookie_max_age = ACCESS_TOKEN_EXPIRE_MINUTES * 60
    response.set_cookie(
        key=cookie_name,
        value=token,
        max_age=cookie_max_age,
        expires=cookie_max_age,
        path=AUTH_COOKIE_PATH,
        domain=domain,
        secure=secure,
        httponly=True,
        samesite=same_site,
    )


def clear_auth_cookie(response: Response) -> None:
    cookie_name, secure, same_site, domain = _get_auth_cookie_config()
    response.delete_cookie(
        key=cookie_name,
        path=AUTH_COOKIE_PATH,
        domain=domain,
        secure=secure,
        httponly=True,
        samesite=same_site,
    )


def _decode_token_payload(token: str, *, verify_exp: bool = True) -> dict[str, Any]:
    decode_options = None if verify_exp else {"verify_exp": False}
    return jwt.decode(
        token,
        _require_jwt_secret_key(),
        algorithms=[ALGORITHM],
        options=decode_options,
    )


def _resolve_token_login_time(
    payload: dict[str, Any], fallback_issued_at: datetime
) -> datetime:
    login_at_raw = payload.get("login_at")
    if not login_at_raw:
        return fallback_issued_at
    try:
        return _normalize_local_datetime(datetime.fromisoformat(str(login_at_raw)))
    except (TypeError, ValueError):
        return fallback_issued_at


def _cleanup_expired_memory_blacklisted_tokens() -> None:
    now = _now_local()
    expired_tokens = [
        token
        for token, expires_at in _memory_blacklisted_tokens.items()
        if expires_at <= now
    ]
    for expired_token in expired_tokens:
        _memory_blacklisted_tokens.pop(expired_token, None)


def _store_memory_blacklisted_token(token: str, expires_at: datetime) -> None:
    with _blacklist_lock:
        _cleanup_expired_memory_blacklisted_tokens()
        _memory_blacklisted_tokens[token] = _normalize_local_datetime(expires_at)


def _is_memory_blacklisted_token(token: str) -> bool:
    with _blacklist_lock:
        _cleanup_expired_memory_blacklisted_tokens()
        expires_at = _memory_blacklisted_tokens.get(token)
        return bool(expires_at and expires_at > _now_local())


def get_user(db: Session, username: str) -> Optional[User]:
    return db.query(User).filter(User.username == username).first()


def create_access_token(
    data: dict[str, Any],
    expires_delta: Optional[timedelta] = None,
    iat_time: Optional[datetime] = None,
) -> str:
    to_encode = data.copy()
    current_time = iat_time or _now_local()
    expire_delta = expires_delta or timedelta(days=ACCESS_TOKEN_HARD_EXPIRE_DAYS)
    expire_at = current_time + expire_delta
    to_encode.update(
        {
            "iat": int(current_time.timestamp()),
            "exp": int(expire_at.timestamp()),
            "login_at": current_time.isoformat(),
        }
    )
    return jwt.encode(to_encode, _require_jwt_secret_key(), algorithm=ALGORITHM)


def _resolve_blacklist_expiration(token: str) -> datetime:
    fallback_expires_at = _now_local() + timedelta(days=ACCESS_TOKEN_HARD_EXPIRE_DAYS)
    try:
        payload = _decode_token_payload(token, verify_exp=False)
        exp_timestamp = payload.get("exp")
        if exp_timestamp is None:
            return fallback_expires_at
        return datetime.fromtimestamp(exp_timestamp, tz=LOCAL_TZ)
    except Exception:
        return fallback_expires_at


def is_token_blacklisted(db: Session, token: str) -> bool:
    if _is_memory_blacklisted_token(token):
        return True

    blacklisted_token = (
        db.query(TokenBlacklist).filter(TokenBlacklist.token == token).first()
    )
    if blacklisted_token:
        _store_memory_blacklisted_token(token, blacklisted_token.expires_at)
        return True
    return False


def _resolve_logout_subject(token: str) -> tuple[int, str]:
    credentials_exception = _build_auth_exception()
    try:
        payload = _decode_token_payload(token)
    except JWTError as exc:
        raise credentials_exception from exc

    user_id = payload.get("user_id")
    permission = payload.get("permission")
    if user_id is None or permission is None:
        raise credentials_exception
    return int(user_id), str(permission)


def validate_token_and_get_user(
    token: str,
    db: Session,
    check_session: bool = True,
    credentials_exception: Optional[HTTPException] = None,
) -> User:
    credentials_exception = credentials_exception or _build_auth_exception()
    try:
        payload = _decode_token_payload(token)
        username = payload.get("sub")
        if username is None:
            raise credentials_exception
        iat_timestamp = payload.get("iat")
        if iat_timestamp is None:
            raise credentials_exception
        token_issued_at = datetime.fromtimestamp(iat_timestamp, tz=LOCAL_TZ)
        token_login_at = _resolve_token_login_time(payload, token_issued_at)
    except JWTError:
        raise credentials_exception

    if is_token_blacklisted(db, token):
        raise credentials_exception

    user = get_user(db, username=username)
    if user is None:
        raise credentials_exception

    last_login_at = getattr(user, "last_login_at", None)
    if (
        not session_manager.is_exempt(user.permission)
        and last_login_at is not None
        and token_login_at < _normalize_local_datetime(last_login_at)
    ):
        raise _build_auth_exception(detail="会话已失效，您的账号可能已在其他设备登录")

    password_updated_at = getattr(user, "password_updated_at", None)
    if password_updated_at is not None:
        password_updated_at_local = _normalize_local_datetime(password_updated_at)
        if token_login_at < password_updated_at_local:
            raise credentials_exception

    if user.last_used_at is not None:
        now = _now_local()
        last_used_at = _normalize_local_datetime(user.last_used_at)
        inactive_seconds = (now - last_used_at).total_seconds()
        if inactive_seconds > USER_ACTIVITY_EXPIRE_SECONDS:
            raise _build_auth_exception(
                detail=f"令牌已过期，您已超过{USER_ACTIVITY_EXPIRE_DAYS}天未使用系统",
            )

    if check_session and not session_manager.validate_session(
        user.id, user.permission, token
    ):
        raise _build_auth_exception(detail="会话已失效，您的账号可能已在其他设备登录")

    user.last_used_at = _now_local()
    db.commit()
    db.refresh(user)
    if check_session:
        session_manager.update_activity(user.id, user.permission)
    return user


def oauth2_scheme(
    request: Request,
    token_from_header: str | None = Depends(oauth2_scheme_header),
) -> str:
    cookie_name, _, _, _ = _get_auth_cookie_config()
    token_from_cookie = request.cookies.get(cookie_name)
    token = token_from_header or token_from_cookie
    if token:
        return token
    raise _build_auth_exception()


def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:
    return validate_token_and_get_user(token, db)


def logout_token(token: str, db: Session) -> None:
    if is_token_blacklisted(db, token):
        return

    user_id, permission = _resolve_logout_subject(token)
    session_manager.revoke_session(user_id, permission)
    expires_at = _resolve_blacklist_expiration(token)
    token_blacklist = TokenBlacklist(
        token=token,
        token_type="bearer",
        expires_at=expires_at,
        user_id=user_id,
    )
    try:
        db.add(token_blacklist)
        db.commit()
    except IntegrityError:
        db.rollback()
    _store_memory_blacklisted_token(token, expires_at)


def reset_auth_runtime_state() -> None:
    with _blacklist_lock:
        _memory_blacklisted_tokens.clear()
