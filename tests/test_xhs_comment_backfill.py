# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tests/test_xhs_comment_backfill.py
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

from argparse import Namespace
from types import SimpleNamespace

import pytest

import tools.xhs_comment_backfill as backfill_module
from tools.xhs_comment_backfill import build_backfill_targets, parse_args


def test_build_backfill_targets_includes_all_notes_by_default() -> None:
    rows = [
        SimpleNamespace(
            note_id="note-1",
            title="title-1",
            xsec_token="token-1",
            note_url="https://www.xiaohongshu.com/explore/note-1?xsec_token=token-1&xsec_source=pc_search",
            comment_count="20",
            local_comment_count=20,
        ),
        SimpleNamespace(
            note_id="note-2",
            title="title-2",
            xsec_token="token-2",
            note_url="https://www.xiaohongshu.com/explore/note-2?xsec_token=token-2&xsec_source=pc_search",
            comment_count="30",
            local_comment_count=5,
        ),
    ]

    targets = build_backfill_targets(rows, only_incomplete=False)

    assert [target.note_id for target in targets] == ["note-1", "note-2"]


def test_build_backfill_targets_skips_complete_notes_in_incomplete_mode() -> None:
    rows = [
        SimpleNamespace(
            note_id="note-1",
            title="title-1",
            xsec_token="token-1",
            note_url="https://www.xiaohongshu.com/explore/note-1?xsec_token=token-1&xsec_source=pc_search",
            comment_count="20",
            local_comment_count=20,
        ),
        SimpleNamespace(
            note_id="note-2",
            title="title-2",
            xsec_token="token-2",
            note_url="https://www.xiaohongshu.com/explore/note-2?xsec_token=token-2&xsec_source=pc_search",
            comment_count="30",
            local_comment_count=5,
        ),
    ]

    targets = build_backfill_targets(rows, only_incomplete=True)

    assert [target.note_id for target in targets] == ["note-2"]


def test_build_backfill_targets_keeps_mismatched_notes_in_incomplete_mode() -> None:
    rows = [
        SimpleNamespace(
            note_id="note-stale",
            title="title-stale",
            xsec_token="token-stale",
            note_url="https://www.xiaohongshu.com/explore/note-stale?xsec_token=token-stale&xsec_source=pc_search",
            comment_count="362",
            local_comment_count=363,
        )
    ]

    targets = build_backfill_targets(rows, only_incomplete=True)

    assert [target.note_id for target in targets] == ["note-stale"]
    assert targets[0].xsec_source == "pc_search"


def test_build_backfill_targets_falls_back_to_note_url_for_xsec_token() -> None:
    rows = [
        SimpleNamespace(
            note_id="note-1",
            title="title-1",
            xsec_token="",
            note_url="https://www.xiaohongshu.com/explore/note-1?xsec_token=token-from-url&xsec_source=pc_search",
            comment_count="20",
            local_comment_count=0,
        )
    ]

    targets = build_backfill_targets(rows, only_incomplete=False)

    assert len(targets) == 1
    assert targets[0].xsec_token == "token-from-url"


def test_build_backfill_targets_includes_recently_active_notes_by_default() -> None:
    rows = [
        SimpleNamespace(
            note_id="note-1",
            title="title-1",
            xsec_token="token-1",
            note_url="https://www.xiaohongshu.com/explore/note-1?xsec_token=token-1&xsec_source=pc_search",
            comment_count="20",
            local_comment_count=0,
            note_last_modify_ts=1_710_000_000_000,
            comment_last_modify_ts=0,
        ),
        SimpleNamespace(
            note_id="note-2",
            title="title-2",
            xsec_token="token-2",
            note_url="https://www.xiaohongshu.com/explore/note-2?xsec_token=token-2&xsec_source=pc_search",
            comment_count="20",
            local_comment_count=0,
            note_last_modify_ts=1_709_990_000_000,
            comment_last_modify_ts=0,
        ),
    ]

    targets = build_backfill_targets(rows, only_incomplete=False, now_ts_ms=1_710_000_000_000)

    assert [target.note_id for target in targets] == ["note-1", "note-2"]


def test_build_backfill_targets_skips_recently_active_notes_when_configured() -> None:
    rows = [
        SimpleNamespace(
            note_id="note-1",
            title="title-1",
            xsec_token="token-1",
            note_url="https://www.xiaohongshu.com/explore/note-1?xsec_token=token-1&xsec_source=pc_search",
            comment_count="20",
            local_comment_count=0,
            note_last_modify_ts=1_710_000_000_000,
            comment_last_modify_ts=0,
        ),
        SimpleNamespace(
            note_id="note-2",
            title="title-2",
            xsec_token="token-2",
            note_url="https://www.xiaohongshu.com/explore/note-2?xsec_token=token-2&xsec_source=pc_search",
            comment_count="20",
            local_comment_count=0,
            note_last_modify_ts=1_709_990_000_000,
            comment_last_modify_ts=0,
        ),
    ]

    targets = build_backfill_targets(
        rows,
        only_incomplete=False,
        skip_recent_minutes=60,
        now_ts_ms=1_710_000_000_000,
    )

    assert [target.note_id for target in targets] == ["note-2"]


def test_parse_args_does_not_skip_recent_notes_by_default() -> None:
    args = parse_args([])

    assert args.only_incomplete is True
    assert args.headless is True
    assert args.run_once is False
    assert args.skip_recent_minutes == 0


def test_parse_args_supports_run_once_and_include_complete() -> None:
    args = parse_args(["--run-once", "--include-complete", "--show-browser"])

    assert args.run_once is True
    assert args.only_incomplete is False
    assert args.headless is False


@pytest.mark.asyncio
async def test_backfill_refreshes_note_detail_without_fetching_comments_when_local_exceeds_remote(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refreshed_note_ids: list[str] = []
    fetched_comment_note_ids: list[str] = []

    class _FakeCrawler:
        user_agent = "pytest"

        async def get_note_detail_async_task(self, **kwargs):
            return {
                "note_id": kwargs["note_id"],
                "xsec_token": kwargs["xsec_token"],
                "xsec_source": kwargs["xsec_source"],
                "user": {},
                "interact_info": {"comment_count": 363},
                "image_list": [],
                "tag_list": [],
            }

        async def get_comments(self, note_id: str, xsec_token: str, semaphore) -> None:
            fetched_comment_note_ids.append(note_id)

        async def close(self) -> None:
            return None

    async def _fake_load_xhs_note_rows():
        return [
            SimpleNamespace(
                note_id="note-1",
                title="title-1",
                xsec_token="token-1",
                note_url="https://www.xiaohongshu.com/explore/note-1?xsec_token=token-1&xsec_source=pc_search",
                comment_count="362",
                local_comment_count=363,
                note_last_modify_ts=0,
                comment_last_modify_ts=0,
            )
        ]

    async def _fake_prepare_xhs_crawler(crawler) -> None:
        return None

    async def _fake_update_xhs_note(note_detail: dict) -> None:
        refreshed_note_ids.append(note_detail["note_id"])

    monkeypatch.setattr(backfill_module, "load_xhs_note_rows", _fake_load_xhs_note_rows)
    monkeypatch.setattr(backfill_module, "prepare_xhs_crawler", _fake_prepare_xhs_crawler)
    monkeypatch.setattr(backfill_module, "XiaoHongShuCrawler", _FakeCrawler)
    monkeypatch.setattr(backfill_module.xhs_store, "update_xhs_note", _fake_update_xhs_note)

    processed = await backfill_module.backfill_all_note_comments(
        Namespace(
            save_data_option="sqlite",
            only_incomplete=True,
            skip_recent_minutes=0,
            limit=0,
            max_comments=0,
            max_concurrency_num=1,
            headless=True,
            enable_cdp_mode=False,
            login_type="cookie",
            disable_sub_comments=False,
            poll_interval_seconds=30,
            run_once=True,
        )
    )

    assert processed == 1
    assert refreshed_note_ids == ["note-1"]
    assert fetched_comment_note_ids == []


@pytest.mark.asyncio
async def test_backfill_refreshes_note_detail_then_fetches_comments_when_remote_is_still_higher(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refreshed_note_ids: list[str] = []
    fetched_comment_note_ids: list[str] = []

    class _FakeCrawler:
        user_agent = "pytest"

        async def get_note_detail_async_task(self, **kwargs):
            return {
                "note_id": kwargs["note_id"],
                "xsec_token": kwargs["xsec_token"],
                "xsec_source": kwargs["xsec_source"],
                "user": {},
                "interact_info": {"comment_count": 12},
                "image_list": [],
                "tag_list": [],
            }

        async def get_comments(self, note_id: str, xsec_token: str, semaphore) -> None:
            fetched_comment_note_ids.append(note_id)

        async def close(self) -> None:
            return None

    async def _fake_load_xhs_note_rows():
        return [
            SimpleNamespace(
                note_id="note-2",
                title="title-2",
                xsec_token="token-2",
                note_url="https://www.xiaohongshu.com/explore/note-2?xsec_token=token-2&xsec_source=pc_search",
                comment_count="10",
                local_comment_count=8,
                note_last_modify_ts=0,
                comment_last_modify_ts=0,
            )
        ]

    async def _fake_prepare_xhs_crawler(crawler) -> None:
        return None

    async def _fake_update_xhs_note(note_detail: dict) -> None:
        refreshed_note_ids.append(note_detail["note_id"])

    monkeypatch.setattr(backfill_module, "load_xhs_note_rows", _fake_load_xhs_note_rows)
    monkeypatch.setattr(backfill_module, "prepare_xhs_crawler", _fake_prepare_xhs_crawler)
    monkeypatch.setattr(backfill_module, "XiaoHongShuCrawler", _FakeCrawler)
    monkeypatch.setattr(backfill_module.xhs_store, "update_xhs_note", _fake_update_xhs_note)

    processed = await backfill_module.backfill_all_note_comments(
        Namespace(
            save_data_option="sqlite",
            only_incomplete=True,
            skip_recent_minutes=0,
            limit=0,
            max_comments=0,
            max_concurrency_num=1,
            headless=True,
            enable_cdp_mode=False,
            login_type="cookie",
            disable_sub_comments=False,
            poll_interval_seconds=30,
            run_once=True,
        )
    )

    assert processed == 1
    assert refreshed_note_ids == ["note-2"]
    assert fetched_comment_note_ids == ["note-2"]


@pytest.mark.asyncio
async def test_backfill_skips_comment_fetch_when_note_refresh_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fetched_comment_note_ids: list[str] = []

    class _FakeCrawler:
        user_agent = "pytest"

        async def get_note_detail_async_task(self, **kwargs):
            return None

        async def get_comments(self, note_id: str, xsec_token: str, semaphore) -> None:
            fetched_comment_note_ids.append(note_id)

        async def close(self) -> None:
            return None

    async def _fake_load_xhs_note_rows():
        return [
            SimpleNamespace(
                note_id="note-3",
                title="title-3",
                xsec_token="token-3",
                note_url="https://www.xiaohongshu.com/explore/note-3?xsec_token=token-3&xsec_source=pc_search",
                comment_count="10",
                local_comment_count=2,
                note_last_modify_ts=0,
                comment_last_modify_ts=0,
            )
        ]

    async def _fake_prepare_xhs_crawler(crawler) -> None:
        return None

    monkeypatch.setattr(backfill_module, "load_xhs_note_rows", _fake_load_xhs_note_rows)
    monkeypatch.setattr(backfill_module, "prepare_xhs_crawler", _fake_prepare_xhs_crawler)
    monkeypatch.setattr(backfill_module, "XiaoHongShuCrawler", _FakeCrawler)

    processed = await backfill_module.backfill_all_note_comments(
        Namespace(
            save_data_option="sqlite",
            only_incomplete=True,
            skip_recent_minutes=0,
            limit=0,
            max_comments=0,
            max_concurrency_num=1,
            headless=True,
            enable_cdp_mode=False,
            login_type="cookie",
            disable_sub_comments=False,
            poll_interval_seconds=30,
            run_once=True,
        )
    )

    assert processed == 1
    assert fetched_comment_note_ids == []
