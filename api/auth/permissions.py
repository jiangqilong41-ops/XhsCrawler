# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/api/auth/permissions.py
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

from typing import Optional

from fastapi import Depends, HTTPException, status

from .db import User
from .service import get_current_user


PERMISSION_ADMIN = "管理员"
PERMISSION_MANAGER = "经理"
PERMISSION_USER = "普通用户"


def check_permission(required_permissions: list[str]):
    async def permission_checker(current_user: User = Depends(get_current_user)):
        if current_user.permission not in required_permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="权限不足，无法访问此资源",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return current_user

    return permission_checker


def admin_required():
    return check_permission([PERMISSION_ADMIN])


def manager_required():
    return check_permission([PERMISSION_ADMIN, PERMISSION_MANAGER])


def user_required():
    return check_permission([PERMISSION_ADMIN, PERMISSION_MANAGER, PERMISSION_USER])


def check_region_permission(required_regions: Optional[list[str]] = None):
    async def region_checker(current_user: User = Depends(get_current_user)):
        if required_regions is None or "all" in current_user.region:
            return current_user

        if not any(region in current_user.region for region in required_regions):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="区域权限不足，无法访问此资源",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return current_user

    return region_checker
