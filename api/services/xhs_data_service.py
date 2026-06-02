# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/api/services/xhs_data_service.py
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

import ast
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote

from sqlalchemy import Integer, cast, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import config
from database.models import XhsNote, XhsNoteComment


DEFAULT_SQLITE_DB_PATH = (
    Path(__file__).resolve().parents[2] / "database" / "sqlite_tables.db"
)
DEFAULT_PAGE_SIZE = 12
DEFAULT_COMMENT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
SUPPORTED_XHS_DB_SAVE_OPTIONS = frozenset({"sqlite", "db", "postgres"})

_ENGINE = None
_ENGINE_KEY: tuple[str, str] | None = None
_SESSION_FACTORY: async_sessionmaker[AsyncSession] | None = None

_REGION_SUFFIXES = (
    "特别行政区",
    "维吾尔自治区",
    "壮族自治区",
    "回族自治区",
    "自治区",
    "省",
    "市",
)
_REGION_SPLITTERS = ("-", "/", "·")
_REGION_ALIAS_MAPPING = {
    "香港": {"中国香港", "香港特别行政区"},
    "香港特别行政区": {"中国香港", "香港"},
    "中国香港": {"香港", "香港特别行政区"},
    "澳门": {"中国澳门", "澳门特别行政区"},
    "澳门特别行政区": {"中国澳门", "澳门"},
    "中国澳门": {"澳门", "澳门特别行政区"},
    "台湾": {"中国台湾", "台湾省"},
    "台湾省": {"中国台湾", "台湾"},
    "中国台湾": {"台湾", "台湾省"},
}
_INVALID_REGION_TEXTS = frozenset({"none", "null", "undefined", "nan"})


def _resolve_sqlite_db_path() -> Path:
    raw_path = os.getenv("SQLITE_DB_PATH")
    if raw_path:
        return Path(raw_path).expanduser().resolve()
    return DEFAULT_SQLITE_DB_PATH.resolve()


def _resolve_xhs_db_type() -> str:
    if config.SAVE_DATA_OPTION in SUPPORTED_XHS_DB_SAVE_OPTIONS:
        return config.SAVE_DATA_OPTION
    return "sqlite"


def _resolve_xhs_db_url(db_type: str) -> str:
    if db_type == "sqlite":
        db_path = _resolve_sqlite_db_path()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite+aiosqlite:///{db_path}"

    if db_type == "db":
        return (
            "mysql+asyncmy://"
            f"{os.getenv('MYSQL_DB_USER', 'root')}:"
            f"{os.getenv('MYSQL_DB_PWD', '123456')}@"
            f"{os.getenv('MYSQL_DB_HOST', 'localhost')}:"
            f"{os.getenv('MYSQL_DB_PORT', 3306)}/"
            f"{os.getenv('MYSQL_DB_NAME', 'media_crawler')}"
        )

    if db_type == "postgres":
        return (
            "postgresql+asyncpg://"
            f"{os.getenv('POSTGRES_DB_USER', 'postgres')}:"
            f"{os.getenv('POSTGRES_DB_PWD', '123456')}@"
            f"{os.getenv('POSTGRES_DB_HOST', 'localhost')}:"
            f"{os.getenv('POSTGRES_DB_PORT', 5432)}/"
            f"{os.getenv('POSTGRES_DB_NAME', 'media_crawler')}"
        )

    raise ValueError(f"Unsupported XHS dashboard db type: {db_type}")


async def _ensure_session_factory() -> async_sessionmaker[AsyncSession]:
    global _ENGINE
    global _ENGINE_KEY
    global _SESSION_FACTORY

    db_type = _resolve_xhs_db_type()
    db_url = _resolve_xhs_db_url(db_type)
    engine_key = (db_type, db_url)
    if _SESSION_FACTORY is not None and _ENGINE_KEY == engine_key:
        return _SESSION_FACTORY

    if _ENGINE is not None:
        await _ENGINE.dispose()

    _ENGINE = create_async_engine(
        db_url,
        echo=False,
    )
    _ENGINE_KEY = engine_key
    _SESSION_FACTORY = async_sessionmaker(
        _ENGINE,
        expire_on_commit=False,
        class_=AsyncSession,
    )
    return _SESSION_FACTORY


@asynccontextmanager
async def open_xhs_session():
    session_factory = await _ensure_session_factory()
    session = session_factory()
    try:
        yield session
    finally:
        await session.close()


def _safe_int(value: Any) -> int:
    if value in (None, ""):
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(str(value)))
        except (TypeError, ValueError):
            return 0


def _normalize_region_text(value: Any) -> str:
    if value is None:
        return ""

    normalized = str(value).strip()
    if not normalized:
        return ""

    if normalized.lower() in _INVALID_REGION_TEXTS:
        return ""

    return normalized


def expand_region_variants(value: str | None) -> set[str]:
    raw_value = _normalize_region_text(value)
    if not raw_value or raw_value == "all":
        return set()

    pending = [raw_value]
    variants: set[str] = set()
    while pending:
        current = str(pending.pop()).strip()
        if not current or current == "all" or current in variants:
            continue

        variants.add(current)

        if current.startswith("中国") and len(current) > 2:
            pending.append(current[2:])
        if current in {"香港", "澳门", "台湾"}:
            pending.append(f"中国{current}")

        for alias in _REGION_ALIAS_MAPPING.get(current, set()):
            pending.append(alias)

        for splitter in _REGION_SPLITTERS:
            if splitter in current:
                pending.extend(part.strip() for part in current.split(splitter))

        for suffix in _REGION_SUFFIXES:
            if current.endswith(suffix) and len(current) > len(suffix):
                pending.append(current[: -len(suffix)])

    return variants


def _normalize_region_keywords(
    region_value: str | Iterable[str] | None,
) -> list[str]:
    if region_value is None:
        return []

    if isinstance(region_value, str):
        raw_values = [region_value]
    else:
        raw_values = list(region_value)

    keywords: set[str] = set()
    for raw in raw_values:
        keywords.update(expand_region_variants(str(raw or "").strip()))
    return sorted(keywords)


def _region_value_matches_keywords(
    value: str | None,
    keywords: set[str],
) -> bool:
    if not keywords:
        return True
    return bool(expand_region_variants(value) & keywords)


def _build_note_region_filter(region_keywords: str | Iterable[str] | None):
    normalized_keywords = _normalize_region_keywords(region_keywords)
    if not normalized_keywords:
        return None

    note_region_conditions = [
        XhsNote.ip_location.like(f"%{keyword}%") for keyword in normalized_keywords
    ]
    comment_region_conditions = [
        XhsNoteComment.ip_location.like(f"%{keyword}%")
        for keyword in normalized_keywords
    ]
    comment_region_exists = (
        select(XhsNoteComment.id)
        .where(
            XhsNoteComment.note_id == XhsNote.note_id,
            or_(*comment_region_conditions),
        )
        .exists()
    )
    return or_(*note_region_conditions, comment_region_exists)


def _parse_text_list(raw_value: Any) -> list[str]:
    if raw_value in (None, ""):
        return []

    if isinstance(raw_value, list):
        return [str(item).strip() for item in raw_value if str(item).strip()]

    text = str(raw_value).strip()
    if not text:
        return []

    # 某些字段会被额外序列化成 JSON 字符串，需要先解开外层包装。
    for _ in range(3):
        parsed_value: Any | None = None
        for parser in (json.loads, ast.literal_eval):
            try:
                parsed_value = parser(text)
            except (ValueError, SyntaxError, json.JSONDecodeError):
                continue
            break

        if parsed_value is None:
            break
        if isinstance(parsed_value, list):
            return [str(item).strip() for item in parsed_value if str(item).strip()]
        if isinstance(parsed_value, str):
            normalized = parsed_value.strip()
            if not normalized or normalized == text:
                text = normalized
                break
            text = normalized
            continue
        break

    return [item.strip() for item in text.split(",") if item.strip()]


def _build_author_profile_url(user_id: Any) -> str:
    if user_id in (None, ""):
        return ""

    normalized_user_id = str(user_id).strip()
    if not normalized_user_id:
        return ""

    return f"https://www.xiaohongshu.com/user/profile/{quote(normalized_user_id, safe='')}"


def _serialize_note(
    note: XhsNote,
    *,
    local_comment_count: int = 0,
) -> dict[str, Any]:
    images = _parse_text_list(note.image_list)
    tags = _parse_text_list(note.tag_list)
    return {
        "note_id": note.note_id,
        "title": note.title or "",
        "nickname": note.nickname or "",
        "avatar": note.avatar or "",
        "type": note.type or "",
        "publish_time": note.time or 0,
        "source_keyword": note.source_keyword or "",
        "liked_count": _safe_int(note.liked_count),
        "collected_count": _safe_int(note.collected_count),
        "comment_count": _safe_int(note.comment_count),
        "local_comment_count": _safe_int(local_comment_count),
        "share_count": _safe_int(note.share_count),
        "note_url": note.note_url or "",
        "author_profile_url": _build_author_profile_url(note.user_id),
        "cover_image": images[0] if images else "",
        "tags": tags,
        "ip_location": _normalize_region_text(note.ip_location),
    }


def _serialize_comment(comment: XhsNoteComment) -> dict[str, Any]:
    return {
        "comment_id": comment.comment_id,
        "nickname": comment.nickname or "",
        "avatar": comment.avatar or "",
        "author_profile_url": _build_author_profile_url(comment.user_id),
        "ip_location": _normalize_region_text(comment.ip_location),
        "content": comment.content or "",
        "create_time": comment.create_time or 0,
        "like_count": _safe_int(comment.like_count),
        "sub_comment_count": _safe_int(comment.sub_comment_count),
        "parent_comment_id": comment.parent_comment_id or "",
    }


def _build_note_filters(
    keyword: str | None,
    source_keyword: str | None,
    note_type: str | None,
    region: str | None,
    allowed_region_keywords: list[str] | None = None,
) -> list[Any]:
    filters: list[Any] = []
    if keyword:
        like_value = f"%{keyword.strip()}%"
        filters.append(
            or_(
                XhsNote.title.like(like_value),
                XhsNote.desc.like(like_value),
                XhsNote.nickname.like(like_value),
            )
        )
    if source_keyword:
        filters.append(XhsNote.source_keyword.like(f"%{source_keyword.strip()}%"))
    if note_type:
        filters.append(XhsNote.type == note_type.strip())
    allowed_region_filter = _build_note_region_filter(allowed_region_keywords)
    if allowed_region_filter is not None:
        filters.append(allowed_region_filter)

    region_filter = _build_note_region_filter(region)
    if region_filter is not None:
        filters.append(region_filter)
    return filters


def _build_note_order(sort: str):
    sort_mapping = {
        "latest": desc(XhsNote.time),
        "captured": desc(func.coalesce(XhsNote.add_ts, 0)),
        "likes": desc(cast(func.coalesce(XhsNote.liked_count, "0"), Integer)),
        "comments": desc(cast(func.coalesce(XhsNote.comment_count, "0"), Integer)),
        "collects": desc(cast(func.coalesce(XhsNote.collected_count, "0"), Integer)),
        "shares": desc(cast(func.coalesce(XhsNote.share_count, "0"), Integer)),
    }
    return sort_mapping.get(sort, sort_mapping["latest"])


async def get_summary(
    *,
    allowed_region_keywords: list[str] | None = None,
) -> dict[str, int]:
    note_scope_filter = _build_note_region_filter(allowed_region_keywords)

    async with open_xhs_session() as session:
        notes_stmt = select(
            func.count(XhsNote.id),
            func.coalesce(
                func.sum(cast(func.coalesce(XhsNote.liked_count, "0"), Integer)),
                0,
            ),
            func.coalesce(
                func.sum(cast(func.coalesce(XhsNote.collected_count, "0"), Integer)),
                0,
            ),
            func.coalesce(
                func.sum(cast(func.coalesce(XhsNote.share_count, "0"), Integer)),
                0,
            ),
            func.coalesce(
                func.count(func.distinct(func.nullif(XhsNote.source_keyword, ""))),
                0,
            ),
            func.coalesce(func.max(XhsNote.time), 0),
        )
        if note_scope_filter is not None:
            notes_stmt = notes_stmt.where(note_scope_filter)
        notes_row = (await session.execute(notes_stmt)).one()

        comments_stmt = select(func.count(XhsNoteComment.id))
        if note_scope_filter is not None:
            visible_note_ids_stmt = select(XhsNote.note_id).where(note_scope_filter)
            comments_stmt = comments_stmt.where(
                XhsNoteComment.note_id.in_(visible_note_ids_stmt)
            )
        total_comments = (await session.execute(comments_stmt)).scalar_one() or 0

        return {
            "total_notes": _safe_int(notes_row[0]),
            "total_comments": _safe_int(total_comments),
            "total_likes": _safe_int(notes_row[1]),
            "total_collects": _safe_int(notes_row[2]),
            "total_shares": _safe_int(notes_row[3]),
            "distinct_keywords": _safe_int(notes_row[4]),
            "latest_publish_time": _safe_int(notes_row[5]),
        }


async def list_regions(
    *,
    allowed_region_keywords: list[str] | None = None,
) -> list[str]:
    async with open_xhs_session() as session:
        note_regions = (
            await session.execute(
                select(XhsNote.ip_location).where(
                    XhsNote.ip_location.is_not(None),
                    XhsNote.ip_location != "",
                )
            )
        ).scalars().all()
        comment_regions = (
            await session.execute(
                select(XhsNoteComment.ip_location).where(
                    XhsNoteComment.ip_location.is_not(None),
                    XhsNoteComment.ip_location != "",
                )
            )
        ).scalars().all()

    normalized_regions = sorted(
        {
            normalized_region
            for region in [*note_regions, *comment_regions]
            if (normalized_region := _normalize_region_text(region))
        }
    )
    allowed_keywords = set(_normalize_region_keywords(allowed_region_keywords))
    if not allowed_keywords:
        return normalized_regions

    return [
        region
        for region in normalized_regions
        if _region_value_matches_keywords(region, allowed_keywords)
    ]


async def list_notes(
    *,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    keyword: str | None = None,
    source_keyword: str | None = None,
    note_type: str | None = None,
    region: str | None = None,
    sort: str = "latest",
    allowed_region_keywords: list[str] | None = None,
) -> dict[str, Any]:
    normalized_page = max(page, 1)
    normalized_page_size = min(max(page_size, 1), MAX_PAGE_SIZE)
    filters = _build_note_filters(
        keyword,
        source_keyword,
        note_type,
        region,
        allowed_region_keywords,
    )
    order_by = _build_note_order(sort)
    local_comment_count_subquery = (
        select(func.count(XhsNoteComment.id))
        .where(XhsNoteComment.note_id == XhsNote.note_id)
        .correlate(XhsNote)
        .scalar_subquery()
    )

    async with open_xhs_session() as session:
        total_stmt = select(func.count(XhsNote.id)).where(*filters)
        total = (await session.execute(total_stmt)).scalar_one() or 0
        pages = (total + normalized_page_size - 1) // normalized_page_size if total else 0

        notes_stmt = (
            select(
                XhsNote,
                local_comment_count_subquery.label("local_comment_count"),
            )
            .where(*filters)
            .order_by(order_by, desc(XhsNote.id))
            .offset((normalized_page - 1) * normalized_page_size)
            .limit(normalized_page_size)
        )
        note_rows = (await session.execute(notes_stmt)).all()

    return {
        "data": [
            _serialize_note(note, local_comment_count=_safe_int(local_comment_count))
            for note, local_comment_count in note_rows
        ],
        "total": _safe_int(total),
        "pages": _safe_int(pages),
        "page": normalized_page,
        "page_size": normalized_page_size,
    }


async def list_note_comments(
    note_id: str,
    *,
    page: int = 1,
    page_size: int = DEFAULT_COMMENT_PAGE_SIZE,
    region: str | None = None,
    allowed_region_keywords: list[str] | None = None,
) -> dict[str, Any]:
    normalized_page = max(page, 1)
    normalized_page_size = min(max(page_size, 1), MAX_PAGE_SIZE)
    allowed_keywords = set(_normalize_region_keywords(allowed_region_keywords))
    requested_keywords = set(_normalize_region_keywords(region))

    async with open_xhs_session() as session:
        comments_stmt = (
            select(XhsNoteComment)
            .where(XhsNoteComment.note_id == note_id)
            .order_by(desc(XhsNoteComment.create_time), desc(XhsNoteComment.id))
        )
        all_comments = (await session.execute(comments_stmt)).scalars().all()

    available_regions = sorted(
        {
            normalized_region
            for comment in all_comments
            if (normalized_region := _normalize_region_text(comment.ip_location))
            and _region_value_matches_keywords(comment.ip_location, allowed_keywords)
        }
    )

    filtered_comments = all_comments
    if requested_keywords and allowed_keywords and not (requested_keywords & allowed_keywords):
        filtered_comments = []
    elif requested_keywords:
        filtered_comments = [
            comment
            for comment in all_comments
            if _region_value_matches_keywords(comment.ip_location, requested_keywords)
        ]

    total = len(filtered_comments)
    pages = (total + normalized_page_size - 1) // normalized_page_size if total else 0
    start = (normalized_page - 1) * normalized_page_size
    end = start + normalized_page_size
    comments = filtered_comments[start:end]

    return {
        "data": [_serialize_comment(comment) for comment in comments],
        "total": _safe_int(total),
        "pages": _safe_int(pages),
        "page": normalized_page,
        "page_size": normalized_page_size,
        "regions": available_regions,
    }
