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
