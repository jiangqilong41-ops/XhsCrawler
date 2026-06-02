# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/api/routers/xhs.py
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

from fastapi import APIRouter, Depends, Query

from ..auth import User, user_required
from ..services.xhs_data_service import (
    expand_region_variants,
    get_summary,
    list_note_comments,
    list_notes,
    list_regions,
)
from .user_management import REGION_CODE_MAPPING

router = APIRouter(prefix="/xhs", tags=["xhs"])


def _resolve_allowed_region_keywords(current_user: User) -> list[str] | None:
    raw_regions = [
        str(region).strip() for region in list(current_user.region or []) if str(region).strip()
    ]
    if not raw_regions or "all" in raw_regions:
        return None

    keywords: set[str] = set()
    for region in raw_regions:
        keywords.update(expand_region_variants(region))
        mapped_region = REGION_CODE_MAPPING.get(region)
        if mapped_region:
            keywords.update(expand_region_variants(mapped_region))
    return sorted(keywords)


@router.get("/summary")
async def get_xhs_summary(current_user: User = Depends(user_required())):
    return {
        "data": await get_summary(
            allowed_region_keywords=_resolve_allowed_region_keywords(current_user)
        )
    }


@router.get("/regions")
async def get_xhs_regions(current_user: User = Depends(user_required())):
    return {
        "data": await list_regions(
            allowed_region_keywords=_resolve_allowed_region_keywords(current_user)
        )
    }


@router.get("/notes")
async def get_xhs_notes(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=100),
    keyword: str | None = Query(default=None),
    source_keyword: str | None = Query(default=None),
    type: str | None = Query(default=None),
    region: str | None = Query(default=None),
    sort: str = Query(default="latest"),
    current_user: User = Depends(user_required()),
):
    return await list_notes(
        page=page,
        page_size=page_size,
        keyword=keyword,
        source_keyword=source_keyword,
        note_type=type,
        region=region,
        sort=sort,
        allowed_region_keywords=_resolve_allowed_region_keywords(current_user),
    )


@router.get("/notes/{note_id}/comments")
async def get_xhs_note_comments(
    note_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    region: str | None = Query(default=None),
    current_user: User = Depends(user_required()),
):
    return await list_note_comments(
        note_id,
        page=page,
        page_size=page_size,
        region=region,
        allowed_region_keywords=_resolve_allowed_region_keywords(current_user),
    )
