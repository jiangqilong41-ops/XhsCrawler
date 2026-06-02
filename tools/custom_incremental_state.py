# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tools/custom_incremental_state.py
# GitHub: https://github.com/NanmiCoder
# Licensed under NON-COMMERCIAL LEARNING LICENSE 1.1
#

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable, Iterable, Optional


SCHEMA_VERSION = 1


def get_object_value(item: Any, *paths: str) -> Any:
    """兼容 dict / pydantic model / 普通对象的字段读取。"""
    for path in paths:
        current = item
        found = True
        for segment in path.split("."):
            if isinstance(current, dict):
                if segment not in current:
                    found = False
                    break
                current = current.get(segment)
            else:
                if not hasattr(current, segment):
                    found = False
                    break
                current = getattr(current, segment)
        if found:
            return current
    return None


def normalize_identifier(value: Any) -> Optional[str]:
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None


def normalize_timestamp(value: Any) -> Optional[int]:
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, datetime):
        return int(value.timestamp())

    text = str(value).strip()
    if not text:
        return None
    if text.isdigit():
        return int(text)
    try:
        return int(float(text))
    except ValueError:
        pass
    try:
        return int(parsedate_to_datetime(text).timestamp())
    except (TypeError, ValueError, IndexError, OverflowError):
        return None


def _bounded_merge(existing: Iterable[str], updates: Iterable[str], limit: int) -> list[str]:
    items: list[str] = []
    seen: set[str] = set()

    for raw in list(existing) + list(updates):
        value = normalize_identifier(raw)
        if not value:
            continue
        if value in seen:
            items.remove(value)
        else:
            seen.add(value)
        items.append(value)

    if limit > 0 and len(items) > limit:
        items = items[-limit:]
    return items


@dataclass
class DetailStateSession:
    content_id: str
    seen_ids_limit: int
    enabled: bool
    state_hit: bool
    existing_seen_comment_ids: list[str] = field(default_factory=list)
    existing_last_comment_ts: int = 0
    existing_last_content_ts: int = 0
    fallback_reason: str = ""
    skipped_comments: int = 0
    recorded_comment_ids: list[str] = field(default_factory=list)
    recorded_comment_ts: int = 0
    content_ts: int = 0

    def should_skip_comment_fetch(self, comment_count: Any) -> bool:
        if not self.enabled or not self.state_hit:
            return False
        normalized_count = normalize_timestamp(comment_count)
        if normalized_count is None:
            return False
        seen_count = len(self.existing_seen_comment_ids)
        if seen_count >= self.seen_ids_limit:
            return False
        return normalized_count <= seen_count

    def filter_comments(
        self,
        comments: list[Any],
        comment_id_getter: Callable[[Any], Any],
        comment_time_getter: Callable[[Any], Any],
    ) -> list[Any]:
        if not self.enabled:
            return comments

        filtered: list[Any] = []
        seen_ids = set(self.existing_seen_comment_ids)
        seen_ids.update(self.recorded_comment_ids)

        for comment in comments:
            comment_id = normalize_identifier(comment_id_getter(comment))
            comment_ts = normalize_timestamp(comment_time_getter(comment))

            if comment_id:
                if comment_id in seen_ids:
                    self.skipped_comments += 1
                    continue
                filtered.append(comment)
                seen_ids.add(comment_id)
                self.recorded_comment_ids.append(comment_id)
                if comment_ts:
                    self.recorded_comment_ts = max(self.recorded_comment_ts, comment_ts)
                continue

            if comment_ts is not None and self.existing_last_comment_ts:
                if comment_ts <= self.existing_last_comment_ts:
                    self.skipped_comments += 1
                    continue
                filtered.append(comment)
                self.recorded_comment_ts = max(self.recorded_comment_ts, comment_ts)
                continue

            # 无法稳定判重时退回全量，避免漏抓新增
            self.fallback_reason = self.fallback_reason or "comment comparator unavailable"
            return comments

        return filtered

    def to_state(self, existing: dict[str, Any]) -> dict[str, Any]:
        if not self.enabled:
            return existing
        seen_comment_ids = _bounded_merge(
            existing.get("seen_comment_ids", []),
            self.recorded_comment_ids,
            self.seen_ids_limit,
        )
        return {
            "schema_version": SCHEMA_VERSION,
            "last_content_ts": max(
                normalize_timestamp(existing.get("last_content_ts")) or 0,
                self.content_ts,
            ),
            "last_comment_ts": max(
                normalize_timestamp(existing.get("last_comment_ts")) or 0,
                self.recorded_comment_ts,
            ),
            "seen_comment_ids": seen_comment_ids,
        }


@dataclass
class CreatorStateSession:
    creator_id: str
    seen_ids_limit: int
    enabled: bool
    state_hit: bool
    existing_seen_content_ids: list[str] = field(default_factory=list)
    existing_last_content_ts: int = 0
    fallback_reason: str = ""
    skipped_contents: int = 0
    recorded_content_ids: list[str] = field(default_factory=list)
    latest_content_ts: int = 0

    def classify_contents(
        self,
        contents: list[Any],
        content_id_getter: Callable[[Any], Any],
        content_time_getter: Callable[[Any], Any],
    ) -> tuple[list[Any], list[Any]]:
        if not self.enabled:
            return contents, []

        new_items: list[Any] = []
        existing_items: list[Any] = []
        seen_ids = set(self.existing_seen_content_ids)

        for content in contents:
            content_id = normalize_identifier(content_id_getter(content))
            content_ts = normalize_timestamp(content_time_getter(content)) or 0
            if content_ts:
                self.latest_content_ts = max(self.latest_content_ts, content_ts)
            if not content_id:
                self.fallback_reason = self.fallback_reason or "content identifier unavailable"
                return contents, []

            self.recorded_content_ids.append(content_id)
            if content_id in seen_ids:
                existing_items.append(content)
                self.skipped_contents += 1
                continue

            seen_ids.add(content_id)
            new_items.append(content)

        return new_items, existing_items

    def to_state(self, existing: dict[str, Any]) -> dict[str, Any]:
        if not self.enabled:
            return existing
        seen_content_ids = _bounded_merge(
            existing.get("seen_content_ids", []),
            self.recorded_content_ids,
            self.seen_ids_limit,
        )
        return {
            "schema_version": SCHEMA_VERSION,
            "last_content_ts": max(
                normalize_timestamp(existing.get("last_content_ts")) or 0,
                self.latest_content_ts,
            ),
            "seen_content_ids": seen_content_ids,
        }


class CustomIncrementalStateStore:
    def __init__(
        self,
        platform: str,
        *,
        state_path: str = "",
        enabled: bool = True,
        seen_ids_limit: int = 2000,
        logger: Any = None,
    ) -> None:
        self.platform = platform
        self.enabled = enabled
        self.seen_ids_limit = seen_ids_limit
        self.logger = logger
        self.fallback_reason = ""
        base_path = Path(state_path) if state_path else Path("cache") / "crawl_state" / f"{platform}.json"
        self.path = base_path
        self._raw_state: Optional[dict[str, dict[str, Any]]] = None
        self._write_lock = asyncio.Lock()

    def _log(self, message: str) -> None:
        if self.logger is None:
            return
        log_method = getattr(self.logger, "info", None)
        if callable(log_method):
            log_method(message)

    def _set_fallback_reason(self, reason: str) -> None:
        if not self.fallback_reason:
            self.fallback_reason = reason
            self._log(f"[custom_incremental_state] fallback to full mode: {reason}")

    def _ensure_loaded(self) -> None:
        if self._raw_state is not None:
            return
        if not self.enabled:
            self._raw_state = {}
            return
        if not self.path.exists():
            self._raw_state = {}
            return
        try:
            content = self.path.read_text(encoding="utf-8").strip()
            if not content:
                self._set_fallback_reason("empty state file")
                self._raw_state = {}
                return
            raw = json.loads(content)
            if not isinstance(raw, dict):
                raise ValueError("state root must be object")
            self._raw_state = raw
        except Exception as exc:
            self._set_fallback_reason(f"invalid state file: {exc}")
            self._raw_state = {}

    def _get_state(self, key: str) -> dict[str, Any]:
        self._ensure_loaded()
        assert self._raw_state is not None
        raw = self._raw_state.get(key, {})
        if not isinstance(raw, dict):
            self._set_fallback_reason(f"invalid state payload for {key}")
            return {}
        if not raw:
            return {}
        return self._validate_state_payload(key, raw)

    def _validate_state_payload(self, key: str, raw: dict[str, Any]) -> dict[str, Any]:
        schema_version = raw.get("schema_version")
        if not isinstance(schema_version, int) or schema_version != SCHEMA_VERSION:
            self._set_fallback_reason(f"invalid schema_version for {key}")
            return {}

        if key.startswith("detail:"):
            return self._validate_detail_state(key, raw)
        if key.startswith("creator:"):
            return self._validate_creator_state(key, raw)
        return raw

    def _validate_detail_state(self, key: str, raw: dict[str, Any]) -> dict[str, Any]:
        if normalize_timestamp(raw.get("last_content_ts")) is None and raw.get("last_content_ts") not in (None, ""):
            self._set_fallback_reason(f"invalid last_content_ts for {key}")
            return {}
        if normalize_timestamp(raw.get("last_comment_ts")) is None and raw.get("last_comment_ts") not in (None, ""):
            self._set_fallback_reason(f"invalid last_comment_ts for {key}")
            return {}
        if not isinstance(raw.get("seen_comment_ids"), list):
            self._set_fallback_reason(f"invalid seen_comment_ids for {key}")
            return {}
        return raw

    def _validate_creator_state(self, key: str, raw: dict[str, Any]) -> dict[str, Any]:
        if normalize_timestamp(raw.get("last_content_ts")) is None and raw.get("last_content_ts") not in (None, ""):
            self._set_fallback_reason(f"invalid last_content_ts for {key}")
            return {}
        if not isinstance(raw.get("seen_content_ids"), list):
            self._set_fallback_reason(f"invalid seen_content_ids for {key}")
            return {}
        return raw

    def begin_detail_session(self, content_id: str) -> DetailStateSession:
        normalized_id = normalize_identifier(content_id) or ""
        raw = self._get_state(f"detail:{normalized_id}")
        return DetailStateSession(
            content_id=normalized_id,
            seen_ids_limit=self.seen_ids_limit,
            enabled=self.enabled and not self.fallback_reason,
            state_hit=bool(raw),
            existing_seen_comment_ids=list(raw.get("seen_comment_ids", [])),
            existing_last_comment_ts=normalize_timestamp(raw.get("last_comment_ts")) or 0,
            existing_last_content_ts=normalize_timestamp(raw.get("last_content_ts")) or 0,
            fallback_reason=self.fallback_reason,
        )

    def begin_creator_session(self, creator_id: str) -> CreatorStateSession:
        normalized_id = normalize_identifier(creator_id) or ""
        raw = self._get_state(f"creator:{normalized_id}")
        return CreatorStateSession(
            creator_id=normalized_id,
            seen_ids_limit=self.seen_ids_limit,
            enabled=self.enabled and not self.fallback_reason,
            state_hit=bool(raw),
            existing_seen_content_ids=list(raw.get("seen_content_ids", [])),
            existing_last_content_ts=normalize_timestamp(raw.get("last_content_ts")) or 0,
            fallback_reason=self.fallback_reason,
        )

    async def save_detail_session(self, session: DetailStateSession) -> None:
        if not session.enabled or session.fallback_reason:
            if session.fallback_reason:
                self._log(
                    f"[custom_incremental_state] detail:{session.content_id} fallback reason: {session.fallback_reason}"
                )
            return
        async with self._write_lock:
            self._ensure_loaded()
            assert self._raw_state is not None
            key = f"detail:{session.content_id}"
            existing = self._raw_state.get(key, {})
            self._raw_state[key] = session.to_state(existing)
            await self._persist()

    async def save_creator_session(self, session: CreatorStateSession) -> None:
        if not session.enabled or session.fallback_reason:
            if session.fallback_reason:
                self._log(
                    f"[custom_incremental_state] creator:{session.creator_id} fallback reason: {session.fallback_reason}"
                )
            return
        async with self._write_lock:
            self._ensure_loaded()
            assert self._raw_state is not None
            key = f"creator:{session.creator_id}"
            existing = self._raw_state.get(key, {})
            self._raw_state[key] = session.to_state(existing)
            await self._persist()

    async def _persist(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self._raw_state or {}, ensure_ascii=False, indent=2, sort_keys=True)
        fd, temp_path = tempfile.mkstemp(prefix=f"{self.platform}-", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file_obj:
                file_obj.write(payload)
                file_obj.flush()
                os.fsync(file_obj.fileno())
            os.replace(temp_path, self.path)
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
