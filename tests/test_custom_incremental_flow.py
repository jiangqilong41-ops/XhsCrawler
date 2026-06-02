# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tests/test_custom_incremental_flow.py
# GitHub: https://github.com/NanmiCoder
# Licensed under NON-COMMERCIAL LEARNING LICENSE 1.1
#

from __future__ import annotations

import pytest

from model.m_baidu_tieba import TiebaComment, TiebaNote
from tools.custom_incremental_state import (
    CustomIncrementalStateStore,
    get_object_value,
)


async def run_detail_flow(
    store: CustomIncrementalStateStore,
    *,
    content_id: str,
    content_ts: int,
    comment_count: int | None,
    comments: list[dict],
    refreshed_ids: list[str],
    saved_comments: list[str],
) -> None:
    refreshed_ids.append(content_id)
    session = store.begin_detail_session(content_id)
    session.content_ts = content_ts
    if session.should_skip_comment_fetch(comment_count):
        await store.save_detail_session(session)
        return
    new_comments = session.filter_comments(
        comments,
        lambda item: item.get("comment_id"),
        lambda item: item.get("create_time"),
    )
    saved_comments.extend([item["comment_id"] for item in new_comments])
    await store.save_detail_session(session)


async def run_model_detail_flow(
    store: CustomIncrementalStateStore,
    *,
    note: TiebaNote,
    comments: list[TiebaComment],
    refreshed_ids: list[str],
    saved_comments: list[str],
) -> None:
    refreshed_ids.append(note.note_id)
    session = store.begin_detail_session(note.note_id)
    if session.should_skip_comment_fetch(note.total_replay_num):
        await store.save_detail_session(session)
        return
    new_comments = session.filter_comments(
        comments,
        lambda item: get_object_value(item, "comment_id"),
        lambda item: get_object_value(item, "publish_time"),
    )
    saved_comments.extend([item.comment_id for item in new_comments])
    await store.save_detail_session(session)


async def run_creator_flow(
    store: CustomIncrementalStateStore,
    *,
    creator_id: str,
    contents: list[dict],
    refreshed_ids: list[str],
    full_processed: list[str],
    incremental_processed: list[str],
) -> None:
    session = store.begin_creator_session(creator_id)
    new_items, existing_items = session.classify_contents(
        contents,
        lambda item: item["content_id"],
        lambda item: item["create_time"],
    )
    full_processed.extend([item["content_id"] for item in new_items])
    incremental_processed.extend([item["content_id"] for item in existing_items])
    refreshed_ids.extend([item["content_id"] for item in contents])
    await store.save_creator_session(session)


@pytest.mark.asyncio
async def test_detail_second_run_refreshes_content_but_skips_old_comments(tmp_path) -> None:
    store = CustomIncrementalStateStore("xhs", state_path=str(tmp_path / "state.json"))
    refreshed_ids: list[str] = []
    saved_comments: list[str] = []

    await run_detail_flow(
        store,
        content_id="note-1",
        content_ts=1,
        comment_count=2,
        comments=[
            {"comment_id": "c-1", "create_time": 101},
            {"comment_id": "c-2", "create_time": 102},
        ],
        refreshed_ids=refreshed_ids,
        saved_comments=saved_comments,
    )

    await run_detail_flow(
        store,
        content_id="note-1",
        content_ts=2,
        comment_count=3,
        comments=[
            {"comment_id": "c-1", "create_time": 101},
            {"comment_id": "c-3", "create_time": 103},
        ],
        refreshed_ids=refreshed_ids,
        saved_comments=saved_comments,
    )

    assert refreshed_ids == ["note-1", "note-1"]
    assert saved_comments == ["c-1", "c-2", "c-3"]


@pytest.mark.asyncio
async def test_creator_second_run_only_processes_new_content(tmp_path) -> None:
    store = CustomIncrementalStateStore("xhs", state_path=str(tmp_path / "state.json"))
    refreshed_ids: list[str] = []
    full_processed: list[str] = []
    incremental_processed: list[str] = []

    await run_creator_flow(
        store,
        creator_id="creator-1",
        contents=[
            {"content_id": "note-1", "create_time": 1},
            {"content_id": "note-2", "create_time": 2},
        ],
        refreshed_ids=refreshed_ids,
        full_processed=full_processed,
        incremental_processed=incremental_processed,
    )

    await run_creator_flow(
        store,
        creator_id="creator-1",
        contents=[
            {"content_id": "note-1", "create_time": 1},
            {"content_id": "note-2", "create_time": 2},
            {"content_id": "note-3", "create_time": 3},
        ],
        refreshed_ids=refreshed_ids,
        full_processed=full_processed,
        incremental_processed=incremental_processed,
    )

    assert full_processed == ["note-1", "note-2", "note-3"]
    assert incremental_processed == ["note-1", "note-2"]
    assert refreshed_ids[-3:] == ["note-1", "note-2", "note-3"]


@pytest.mark.asyncio
async def test_disabled_or_broken_state_degrades_to_full_flow(tmp_path) -> None:
    broken_path = tmp_path / "state.json"
    broken_path.write_text("{broken", encoding="utf-8")
    store = CustomIncrementalStateStore("tieba", state_path=str(broken_path))
    refreshed_ids: list[str] = []
    saved_comments: list[str] = []
    note = TiebaNote(
        note_id="123",
        title="title",
        note_url="https://tieba.baidu.com/p/123",
        publish_time="",
        user_link="",
        user_nickname="",
        user_avatar="",
        tieba_name="bar",
        tieba_link="https://tieba.baidu.com/f?kw=bar",
        total_replay_num=2,
    )
    comments = [
        TiebaComment(
            comment_id="c-1",
            content="1",
            user_link="",
            user_nickname="",
            user_avatar="",
            publish_time="无法比较的时间",
            note_id="123",
            note_url="https://tieba.baidu.com/p/123",
            tieba_id="1",
            tieba_name="bar",
            tieba_link="https://tieba.baidu.com/f?kw=bar",
        ),
        TiebaComment(
            comment_id="c-2",
            content="2",
            user_link="",
            user_nickname="",
            user_avatar="",
            publish_time="仍然不可比较",
            note_id="123",
            note_url="https://tieba.baidu.com/p/123",
            tieba_id="1",
            tieba_name="bar",
            tieba_link="https://tieba.baidu.com/f?kw=bar",
        ),
    ]

    await run_model_detail_flow(
        store,
        note=note,
        comments=comments,
        refreshed_ids=refreshed_ids,
        saved_comments=saved_comments,
    )

    assert refreshed_ids == ["123"]
    assert saved_comments == ["c-1", "c-2"]
    assert store.fallback_reason
