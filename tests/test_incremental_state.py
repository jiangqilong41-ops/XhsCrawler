# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tests/test_incremental_state.py
# GitHub: https://github.com/NanmiCoder
# Licensed under NON-COMMERCIAL LEARNING LICENSE 1.1
#

import json

import pytest

from tools.custom_incremental_state import CustomIncrementalStateStore, SCHEMA_VERSION


@pytest.mark.asyncio
async def test_state_file_is_created_and_loaded(tmp_path) -> None:
    state_path = tmp_path / "crawl.json"
    store = CustomIncrementalStateStore("xhs", state_path=str(state_path))

    detail_session = store.begin_detail_session("note-1")
    detail_session.content_ts = 123
    detail_session.recorded_comment_ids.extend(["c-1", "c-2"])
    detail_session.recorded_comment_ts = 456
    await store.save_detail_session(detail_session)

    reloaded = CustomIncrementalStateStore("xhs", state_path=str(state_path))
    second_session = reloaded.begin_detail_session("note-1")

    assert second_session.state_hit is True
    assert second_session.existing_last_content_ts == 123
    assert second_session.existing_last_comment_ts == 456
    assert second_session.existing_seen_comment_ids == ["c-1", "c-2"]


@pytest.mark.asyncio
async def test_invalid_or_empty_state_file_falls_back_to_empty_state(tmp_path) -> None:
    empty_path = tmp_path / "empty.json"
    empty_path.write_text("", encoding="utf-8")
    empty_store = CustomIncrementalStateStore("xhs", state_path=str(empty_path))
    assert empty_store.begin_detail_session("note-1").state_hit is False
    assert empty_store.fallback_reason == "empty state file"

    broken_path = tmp_path / "broken.json"
    broken_path.write_text("{oops", encoding="utf-8")
    broken_store = CustomIncrementalStateStore("xhs", state_path=str(broken_path))
    assert broken_store.begin_creator_session("user-1").state_hit is False
    assert "invalid state file" in broken_store.fallback_reason


@pytest.mark.asyncio
async def test_invalid_state_field_types_are_treated_as_bad_state(tmp_path) -> None:
    state_path = tmp_path / "invalid-fields.json"
    state_path.write_text(
        json.dumps(
            {
                "detail:note-1": {
                    "schema_version": SCHEMA_VERSION,
                    "last_content_ts": 1,
                    "last_comment_ts": 2,
                    "seen_comment_ids": "comment-1",
                },
                "creator:user-1": {
                    "schema_version": SCHEMA_VERSION,
                    "last_content_ts": 3,
                    "seen_content_ids": "content-1",
                },
            }
        ),
        encoding="utf-8",
    )

    detail_store = CustomIncrementalStateStore("xhs", state_path=str(state_path))
    detail_session = detail_store.begin_detail_session("note-1")
    assert detail_session.state_hit is False
    assert detail_session.existing_seen_comment_ids == []
    assert "invalid seen_comment_ids" in detail_store.fallback_reason

    creator_store = CustomIncrementalStateStore("xhs", state_path=str(state_path))
    creator_session = creator_store.begin_creator_session("user-1")
    assert creator_session.state_hit is False
    assert creator_session.existing_seen_content_ids == []
    assert "invalid seen_content_ids" in creator_store.fallback_reason


@pytest.mark.asyncio
async def test_key_conflict_is_separated_between_detail_and_creator(tmp_path) -> None:
    state_path = tmp_path / "crawl.json"
    store = CustomIncrementalStateStore("xhs", state_path=str(state_path))

    detail_session = store.begin_detail_session("same-id")
    detail_session.content_ts = 1
    detail_session.recorded_comment_ids.append("comment-1")
    await store.save_detail_session(detail_session)

    creator_session = store.begin_creator_session("same-id")
    creator_session.latest_content_ts = 2
    creator_session.recorded_content_ids.append("content-1")
    await store.save_creator_session(creator_session)

    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert payload["detail:same-id"]["seen_comment_ids"] == ["comment-1"]
    assert payload["creator:same-id"]["seen_content_ids"] == ["content-1"]


@pytest.mark.asyncio
async def test_seen_ids_are_bounded_and_keep_latest_entries(tmp_path) -> None:
    state_path = tmp_path / "crawl.json"
    store = CustomIncrementalStateStore(
        "xhs",
        state_path=str(state_path),
        seen_ids_limit=3,
    )

    detail_session = store.begin_detail_session("note-1")
    detail_session.recorded_comment_ids.extend(["c-1", "c-2", "c-3", "c-4"])
    await store.save_detail_session(detail_session)

    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert payload["detail:note-1"]["seen_comment_ids"] == ["c-2", "c-3", "c-4"]


@pytest.mark.asyncio
async def test_atomic_write_does_not_replace_existing_state_on_failure(tmp_path, monkeypatch) -> None:
    state_path = tmp_path / "crawl.json"
    state_path.write_text(
        json.dumps(
            {
                "detail:note-1": {
                    "schema_version": SCHEMA_VERSION,
                    "last_content_ts": 1,
                    "last_comment_ts": 2,
                    "seen_comment_ids": ["stable"],
                }
            }
        ),
        encoding="utf-8",
    )
    store = CustomIncrementalStateStore("xhs", state_path=str(state_path))
    session = store.begin_detail_session("note-1")
    session.recorded_comment_ids.append("new")

    def _boom(_src: str, _dst: str) -> None:
        raise OSError("replace failed")

    monkeypatch.setattr("tools.custom_incremental_state.os.replace", _boom)

    with pytest.raises(OSError):
        await store.save_detail_session(session)

    payload = json.loads(state_path.read_text(encoding="utf-8"))
    assert payload["detail:note-1"]["seen_comment_ids"] == ["stable"]
