# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/api/auth/settings.py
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

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_AUTH_DB_PATH = PROJECT_ROOT / "database" / "sqlite_tables.db"


@dataclass(frozen=True)
class AuthSettings:
    jwt_secret_key: str | None
    auth_db_path: Path
    admin_username: str | None
    admin_password: str | None
    admin_name: str | None
    auth_cookie_name: str
    auth_cookie_secure: bool
    auth_cookie_samesite: str
    auth_cookie_domain: str | None

    @property
    def admin_bootstrap_ready(self) -> bool:
        return bool(self.admin_username and self.admin_password)


def _resolve_auth_db_path(raw_path: str | None) -> Path:
    if not raw_path:
        return DEFAULT_AUTH_DB_PATH

    path = Path(raw_path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def _parse_bool(raw_value: str | None, default: bool = False) -> bool:
    if raw_value is None:
        return default
    return raw_value.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_same_site(raw_value: str | None) -> str:
    value = (raw_value or "lax").strip().lower()
    if value not in {"lax", "strict", "none"}:
        return "lax"
    return value


@lru_cache(maxsize=1)
def get_auth_settings() -> AuthSettings:
    return AuthSettings(
        jwt_secret_key=os.getenv("JWT_SECRET_KEY") or os.getenv("SECRET_KEY"),
        auth_db_path=_resolve_auth_db_path(os.getenv("SQLITE_DB_PATH")),
        admin_username=(os.getenv("WEBUI_ADMIN_USERNAME") or "").strip() or None,
        admin_password=os.getenv("WEBUI_ADMIN_PASSWORD"),
        admin_name=(os.getenv("WEBUI_ADMIN_NAME") or "").strip() or None,
        auth_cookie_name=(os.getenv("WEBUI_AUTH_COOKIE_NAME") or "mc_access_token").strip() or "mc_access_token",
        auth_cookie_secure=_parse_bool(os.getenv("WEBUI_AUTH_COOKIE_SECURE"), default=False),
        auth_cookie_samesite=_resolve_same_site(os.getenv("WEBUI_AUTH_COOKIE_SAMESITE")),
        auth_cookie_domain=(os.getenv("WEBUI_AUTH_COOKIE_DOMAIN") or "").strip() or None,
    )


def clear_auth_settings_cache() -> None:
    get_auth_settings.cache_clear()
