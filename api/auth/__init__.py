# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/api/auth/__init__.py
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

from .db import TokenBlacklist, User, get_db, init_auth_database, open_session
from .permissions import admin_required, manager_required, user_required
from .service import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    clear_auth_cookie,
    create_access_token,
    get_current_user,
    logout_token,
    oauth2_scheme,
    set_auth_cookie,
    reset_auth_runtime_state,
    validate_token_and_get_user,
)

__all__ = [
    "ACCESS_TOKEN_EXPIRE_MINUTES",
    "TokenBlacklist",
    "User",
    "admin_required",
    "clear_auth_cookie",
    "create_access_token",
    "get_current_user",
    "get_db",
    "init_auth_database",
    "logout_token",
    "manager_required",
    "oauth2_scheme",
    "open_session",
    "set_auth_cookie",
    "user_required",
    "reset_auth_runtime_state",
    "validate_token_and_get_user",
]
