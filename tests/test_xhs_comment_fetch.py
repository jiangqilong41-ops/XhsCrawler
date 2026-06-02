# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tests/test_xhs_comment_fetch.py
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

import asyncio
from types import SimpleNamespace

import pytest
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

import config
import media_platform.xhs.core as xhs_core_module
from media_platform.xhs.client import XiaoHongShuClient
from media_platform.xhs.core import XiaoHongShuCrawler
from tools.custom_incremental_state import CustomIncrementalStateStore
from tools import utils


@pytest.mark.asyncio
async def test_xhs_client_get_note_all_comments_treats_zero_as_unlimited(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pages = [
        {
            "has_more": True,
            "cursor": "cursor-1",
            "comments": [
                {"id": "c-1", "note_id": "note-1"},
                {"id": "c-2", "note_id": "note-1"},
            ],
        },
        {
            "has_more": False,
            "cursor": "",
            "comments": [
                {"id": "c-3", "note_id": "note-1"},
                {"id": "c-4", "note_id": "note-1"},
            ],
        },
    ]
    seen_comment_ids: list[str] = []
    callback_comment_ids: list[str] = []

    client = XiaoHongShuClient(
        headers={"User-Agent": "pytest", "Cookie": ""},
        playwright_page=SimpleNamespace(),
        cookie_dict={},
    )

    async def _fake_get_note_comments(note_id: str, xsec_token: str, cursor: str = ""):
        return pages.pop(0)

    async def _fake_get_comments_all_sub_comments(**kwargs):
        return []

    async def _fake_callback(note_id: str, comments: list[dict]) -> None:
        callback_comment_ids.extend(comment["id"] for comment in comments)

    monkeypatch.setattr(client, "get_note_comments", _fake_get_note_comments)
    monkeypatch.setattr(client, "get_comments_all_sub_comments", _fake_get_comments_all_sub_comments)

    comments = await client.get_note_all_comments(
        note_id="note-1",
        xsec_token="token-1",
        crawl_interval=0,
        callback=_fake_callback,
        max_count=0,
    )
    seen_comment_ids.extend(comment["id"] for comment in comments)

    assert seen_comment_ids == ["c-1", "c-2", "c-3", "c-4"]
    assert callback_comment_ids == ["c-1", "c-2", "c-3", "c-4"]


@pytest.mark.asyncio
async def test_xhs_client_get_note_all_comments_does_not_let_sub_comments_consume_top_level_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pages = [
        {
            "has_more": True,
            "cursor": "cursor-1",
            "comments": [
                {"id": "c-1", "note_id": "note-1"},
                {"id": "c-2", "note_id": "note-1"},
            ],
        },
        {
            "has_more": False,
            "cursor": "",
            "comments": [
                {"id": "c-3", "note_id": "note-1"},
                {"id": "c-4", "note_id": "note-1"},
            ],
        },
    ]
    top_level_batches: list[list[str]] = []

    client = XiaoHongShuClient(
        headers={"User-Agent": "pytest", "Cookie": ""},
        playwright_page=SimpleNamespace(),
        cookie_dict={},
    )

    async def _fake_get_note_comments(note_id: str, xsec_token: str, cursor: str = ""):
        return pages.pop(0)

    async def _fake_get_comments_all_sub_comments(**kwargs):
        return [{"id": "sub-1", "note_id": kwargs["comments"][0]["note_id"]}]

    async def _fake_callback(note_id: str, comments: list[dict]) -> None:
        top_level_batches.append([comment["id"] for comment in comments])

    monkeypatch.setattr(client, "get_note_comments", _fake_get_note_comments)
    monkeypatch.setattr(client, "get_comments_all_sub_comments", _fake_get_comments_all_sub_comments)

    comments = await client.get_note_all_comments(
        note_id="note-1",
        xsec_token="token-1",
        crawl_interval=0,
        callback=_fake_callback,
        max_count=3,
    )

    top_level_ids = [comment["id"] for comment in comments if comment["id"].startswith("c-")]

    assert top_level_ids == ["c-1", "c-2", "c-3"]
    assert top_level_batches[0] == ["c-1", "c-2"]
    assert top_level_batches[1] == ["c-3"]


@pytest.mark.asyncio
async def test_xhs_get_comments_uses_xhs_specific_default_comment_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    captured: dict[str, object] = {}

    async def _fake_get_note_all_comments(**kwargs) -> None:
        captured["max_count"] = kwargs["max_count"]

    async def _fake_sleep_for_scene(scene: str, reason: str = "") -> float:
        return 0.0

    crawler.xhs_client = SimpleNamespace(get_note_all_comments=_fake_get_note_all_comments)

    monkeypatch.setattr(config, "ENABLE_GET_COMMENTS", True)
    monkeypatch.setattr(config, "XHS_MAX_COMMENTS_COUNT_SINGLENOTES", 0, raising=False)
    monkeypatch.setattr(utils, "get_scene_delay_seconds", lambda scene: 0.0, raising=False)
    monkeypatch.setattr(utils, "sleep_for_scene", _fake_sleep_for_scene, raising=False)

    await crawler.get_comments("note-1", "token-1", semaphore=asyncio.Semaphore(1))

    assert captured["max_count"] == 0


@pytest.mark.asyncio
async def test_xhs_fetch_specified_note_comments_uses_initial_full_then_incremental(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    crawler = XiaoHongShuCrawler()
    crawler.custom_state = CustomIncrementalStateStore(
        "xhs",
        state_path=str(tmp_path / "xhs-detail-state.json"),
        enabled=True,
        seen_ids_limit=2000,
        logger=None,
    )
    full_comment_calls: list[tuple[str, str]] = []
    incremental_calls: list[tuple[str, str]] = []
    saved_comment_batches: list[tuple[str, list[str]]] = []

    async def _fake_get_note_all_comments(**kwargs) -> list[dict]:
        full_comment_calls.append((kwargs["note_id"], kwargs["xsec_token"]))
        comments = [
            {
                "id": "c-1",
                "create_time": 101,
                "note_id": kwargs["note_id"],
            }
        ]
        callback = kwargs.get("callback")
        if callback:
            await callback(kwargs["note_id"], comments)
        return comments

    async def _fake_get_comments_incremental(
        note_id: str,
        xsec_token: str,
        note_detail: dict,
    ) -> None:
        incremental_calls.append((note_id, xsec_token))

    async def _fake_batch_update_xhs_note_comments(note_id: str, comments: list[dict]) -> None:
        saved_comment_batches.append((note_id, [comment["id"] for comment in comments]))

    async def _fake_sleep_for_scene(scene: str, reason: str = "") -> float:
        return 0.0

    crawler.xhs_client = SimpleNamespace(get_note_all_comments=_fake_get_note_all_comments)

    monkeypatch.setattr(config, "XHS_SPECIFIED_NOTE_INITIAL_FULL_COMMENTS", True, raising=False)
    monkeypatch.setattr(config, "XHS_SPECIFIED_NOTE_FORCE_FULL_COMMENTS", False, raising=False)
    monkeypatch.setattr(utils, "get_scene_delay_seconds", lambda scene: 0.0, raising=False)
    monkeypatch.setattr(utils, "sleep_for_scene", _fake_sleep_for_scene, raising=False)
    monkeypatch.setattr(xhs_core_module.xhs_store, "batch_update_xhs_note_comments", _fake_batch_update_xhs_note_comments)
    monkeypatch.setattr(crawler, "get_comments_incremental", _fake_get_comments_incremental)

    note_detail = {
        "note_id": "note-1",
        "xsec_token": "token-1",
        "last_update_time": 100,
    }

    await crawler._fetch_specified_note_comments(note_detail)
    await crawler._fetch_specified_note_comments(note_detail)

    assert full_comment_calls == [("note-1", "token-1")]
    assert incremental_calls == [("note-1", "token-1")]
    assert saved_comment_batches == [("note-1", ["c-1"])]


@pytest.mark.asyncio
async def test_xhs_get_specified_notes_fetches_full_comments_when_forced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    full_comment_calls: list[tuple[str, str]] = []
    incremental_calls: list[tuple[str, str]] = []

    async def _fake_get_note_detail_async_task(**kwargs):
        return {
            "note_id": kwargs["note_id"],
            "xsec_token": kwargs["xsec_token"],
        }

    async def _fake_update_xhs_note(note_detail: dict) -> None:
        return None

    async def _fake_get_notice_media(note_detail: dict) -> None:
        return None

    async def _fake_get_comments(note_id: str, xsec_token: str, semaphore) -> None:
        full_comment_calls.append((note_id, xsec_token))

    async def _fake_get_comments_incremental(
        note_id: str,
        xsec_token: str,
        note_detail: dict,
    ) -> None:
        incremental_calls.append((note_id, xsec_token))

    monkeypatch.setattr(config, "ENABLE_GET_COMMENTS", True)
    monkeypatch.setattr(config, "XHS_SPECIFIED_NOTE_INITIAL_FULL_COMMENTS", True, raising=False)
    monkeypatch.setattr(config, "XHS_SPECIFIED_NOTE_FORCE_FULL_COMMENTS", True, raising=False)
    monkeypatch.setattr(
        config,
        "XHS_SPECIFIED_NOTE_URL_LIST",
        [
            "https://www.xiaohongshu.com/explore/note-1"
            "?xsec_token=token-1&xsec_source=pc_search"
        ],
        raising=False,
    )
    monkeypatch.setattr(
        xhs_core_module,
        "parse_note_info_from_note_url",
        lambda _url: SimpleNamespace(
            note_id="note-1",
            xsec_source="pc_search",
            xsec_token="token-1",
        ),
    )
    monkeypatch.setattr(crawler, "get_note_detail_async_task", _fake_get_note_detail_async_task)
    monkeypatch.setattr(xhs_core_module.xhs_store, "update_xhs_note", _fake_update_xhs_note)
    monkeypatch.setattr(crawler, "get_notice_media", _fake_get_notice_media)
    monkeypatch.setattr(crawler, "get_comments", _fake_get_comments)
    monkeypatch.setattr(crawler, "get_comments_incremental", _fake_get_comments_incremental)

    await crawler.get_specified_notes()

    assert full_comment_calls == [("note-1", "token-1")]
    assert incremental_calls == []


@pytest.mark.asyncio
async def test_xhs_get_specified_notes_reuses_shared_detail_semaphore(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    captured_semaphores: list[asyncio.Semaphore] = []

    async def _fake_get_note_detail_async_task(**kwargs):
        captured_semaphores.append(kwargs["semaphore"])
        return {
            "note_id": kwargs["note_id"],
            "xsec_token": kwargs["xsec_token"],
        }

    async def _fake_update_xhs_note(note_detail: dict) -> None:
        return None

    async def _fake_get_notice_media(note_detail: dict) -> None:
        return None

    async def _fake_fetch_specified_note_comments(note_detail: dict) -> None:
        return None

    note_urls = [
        "https://www.xiaohongshu.com/explore/note-1?xsec_token=token-1&xsec_source=pc_search",
        "https://www.xiaohongshu.com/explore/note-2?xsec_token=token-2&xsec_source=pc_search",
    ]

    def _fake_parse(url: str) -> SimpleNamespace:
        note_id = "note-1" if "note-1" in url else "note-2"
        token = "token-1" if "note-1" in url else "token-2"
        return SimpleNamespace(
            note_id=note_id,
            xsec_source="pc_search",
            xsec_token=token,
        )

    monkeypatch.setattr(config, "ENABLE_GET_COMMENTS", True)
    monkeypatch.setattr(config, "XHS_SPECIFIED_NOTE_INITIAL_FULL_COMMENTS", True, raising=False)
    monkeypatch.setattr(config, "XHS_SPECIFIED_NOTE_FORCE_FULL_COMMENTS", False, raising=False)
    monkeypatch.setattr(config, "XHS_SPECIFIED_NOTE_URL_LIST", note_urls, raising=False)
    monkeypatch.setattr(xhs_core_module, "parse_note_info_from_note_url", _fake_parse)
    monkeypatch.setattr(crawler, "get_note_detail_async_task", _fake_get_note_detail_async_task)
    monkeypatch.setattr(xhs_core_module.xhs_store, "update_xhs_note", _fake_update_xhs_note)
    monkeypatch.setattr(crawler, "get_notice_media", _fake_get_notice_media)
    monkeypatch.setattr(crawler, "_fetch_specified_note_comments", _fake_fetch_specified_note_comments)

    await crawler.get_specified_notes()

    assert len(captured_semaphores) == 2
    assert captured_semaphores[0] is captured_semaphores[1]


@pytest.mark.asyncio
async def test_xhs_search_routes_comments_by_existing_note_and_local_comment_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    updated_note_ids: list[str] = []
    full_comment_batches: list[list[str]] = []
    incremental_calls: list[str] = []
    seeded_note_ids: list[str] = []

    async def _fake_get_note_by_keyword(**kwargs):
        return {
            "has_more": False,
            "items": [
                {
                    "id": "note-new",
                    "xsec_source": "pc_search",
                    "xsec_token": "token-new",
                },
                {
                    "id": "note-existing-no-comments",
                    "xsec_source": "pc_search",
                    "xsec_token": "token-no-comments",
                },
                {
                    "id": "note-existing-with-comments",
                    "xsec_source": "pc_search",
                    "xsec_token": "token-with-comments",
                },
            ],
        }

    async def _fake_get_note_detail_async_task(**kwargs):
        return {
            "note_id": kwargs["note_id"],
            "xsec_token": kwargs["xsec_token"],
            "interact_info": {"comment_count": 5},
        }

    async def _fake_update_xhs_note(note_detail: dict) -> None:
        updated_note_ids.append(note_detail["note_id"])

    async def _fake_batch_get_note_comments(note_ids: list[str], xsec_tokens: list[str]) -> None:
        full_comment_batches.append(note_ids)

    async def _fake_get_comments_incremental(note_id: str, xsec_token: str, note_detail: dict) -> None:
        incremental_calls.append(note_id)

    async def _fake_seed_search_note_incremental_state(note_id: str) -> None:
        seeded_note_ids.append(note_id)

    async def _fake_sleep_for_scene(scene: str, reason: str = "") -> float:
        return 0.0

    async def _fake_get_notice_media(note_detail: dict) -> None:
        return None

    async def _fake_count_existing_search_results(note_ids: list[str]) -> int:
        return 0

    monkeypatch.setattr(config, "KEYWORDS", "pytest-keyword")
    monkeypatch.setattr(config, "START_PAGE", 1)
    monkeypatch.setattr(config, "CRAWLER_MAX_NOTES_COUNT", 20)
    monkeypatch.setattr(config, "MAX_CONCURRENCY_NUM", 1)
    monkeypatch.setattr(config, "SORT_TYPE", "popularity_descending")
    monkeypatch.setattr(config, "SAVE_DATA_OPTION", "sqlite")
    monkeypatch.setattr(
        crawler,
        "xhs_client",
        SimpleNamespace(get_note_by_keyword=_fake_get_note_by_keyword),
        raising=False,
    )
    monkeypatch.setattr(crawler, "get_note_detail_async_task", _fake_get_note_detail_async_task)
    monkeypatch.setattr(crawler, "_count_existing_search_results", _fake_count_existing_search_results)
    async def _fake_load_existing_search_note_ids(note_ids: list[str]) -> set[str]:
        return {"note-existing-no-comments", "note-existing-with-comments"}

    async def _fake_load_local_comment_counts(note_ids: list[str]) -> dict[str, int]:
        return {
            "note-existing-no-comments": 0,
            "note-existing-with-comments": 2,
        }

    monkeypatch.setattr(crawler, "_load_existing_search_note_ids", _fake_load_existing_search_note_ids)
    monkeypatch.setattr(crawler, "_load_local_comment_counts", _fake_load_local_comment_counts)
    monkeypatch.setattr(crawler, "batch_get_note_comments", _fake_batch_get_note_comments)
    monkeypatch.setattr(crawler, "get_comments_incremental", _fake_get_comments_incremental)
    monkeypatch.setattr(
        crawler,
        "_seed_detail_state_from_db_comments",
        _fake_seed_search_note_incremental_state,
    )
    monkeypatch.setattr(crawler, "get_notice_media", _fake_get_notice_media)
    monkeypatch.setattr(utils, "sleep_for_scene", _fake_sleep_for_scene, raising=False)
    monkeypatch.setattr(xhs_core_module.xhs_store, "update_xhs_note", _fake_update_xhs_note)

    await crawler.search()

    assert updated_note_ids == [
        "note-new",
        "note-existing-no-comments",
        "note-existing-with-comments",
    ]
    assert full_comment_batches == [["note-new", "note-existing-no-comments"]]
    assert incremental_calls == ["note-existing-with-comments"]
    assert seeded_note_ids == ["note-existing-with-comments"]


@pytest.mark.asyncio
async def test_xhs_search_keeps_full_comment_fetch_for_non_sql_save_options(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    full_comment_batches: list[list[str]] = []
    incremental_calls: list[str] = []

    async def _fake_get_note_by_keyword(**kwargs):
        return {
            "has_more": False,
            "items": [
                {
                    "id": "note-1",
                    "xsec_source": "pc_search",
                    "xsec_token": "token-1",
                },
                {
                    "id": "note-2",
                    "xsec_source": "pc_search",
                    "xsec_token": "token-2",
                },
            ],
        }

    async def _fake_get_note_detail_async_task(**kwargs):
        return {
            "note_id": kwargs["note_id"],
            "xsec_token": kwargs["xsec_token"],
            "interact_info": {"comment_count": 3},
        }

    async def _fake_batch_get_note_comments(note_ids: list[str], xsec_tokens: list[str]) -> None:
        full_comment_batches.append(note_ids)

    async def _fake_get_comments_incremental(note_id: str, xsec_token: str, note_detail: dict) -> None:
        incremental_calls.append(note_id)

    async def _fake_update_xhs_note(note_detail: dict) -> None:
        return None

    async def _fake_sleep_for_scene(scene: str, reason: str = "") -> float:
        return 0.0

    async def _fake_get_notice_media(note_detail: dict) -> None:
        return None

    async def _fake_count_existing_search_results(note_ids: list[str]) -> int:
        return 0

    async def _fail_if_called(note_ids: list[str]):
        raise AssertionError("database pre-query should not run for non-SQL save options")

    monkeypatch.setattr(config, "KEYWORDS", "pytest-keyword")
    monkeypatch.setattr(config, "START_PAGE", 1)
    monkeypatch.setattr(config, "CRAWLER_MAX_NOTES_COUNT", 20)
    monkeypatch.setattr(config, "MAX_CONCURRENCY_NUM", 1)
    monkeypatch.setattr(config, "SORT_TYPE", "popularity_descending")
    monkeypatch.setattr(config, "SAVE_DATA_OPTION", "jsonl")
    monkeypatch.setattr(
        crawler,
        "xhs_client",
        SimpleNamespace(get_note_by_keyword=_fake_get_note_by_keyword),
        raising=False,
    )
    monkeypatch.setattr(crawler, "get_note_detail_async_task", _fake_get_note_detail_async_task)
    monkeypatch.setattr(crawler, "_count_existing_search_results", _fake_count_existing_search_results)
    monkeypatch.setattr(crawler, "_load_existing_search_note_ids", _fail_if_called)
    monkeypatch.setattr(crawler, "batch_get_note_comments", _fake_batch_get_note_comments)
    monkeypatch.setattr(crawler, "get_comments_incremental", _fake_get_comments_incremental)
    monkeypatch.setattr(crawler, "get_notice_media", _fake_get_notice_media)
    monkeypatch.setattr(utils, "sleep_for_scene", _fake_sleep_for_scene, raising=False)
    monkeypatch.setattr(xhs_core_module.xhs_store, "update_xhs_note", _fake_update_xhs_note)

    await crawler.search()

    assert full_comment_batches == [["note-1", "note-2"]]
    assert incremental_calls == []


@pytest.mark.asyncio
async def test_xhs_seed_detail_state_from_db_comments_creates_state_when_missing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    crawler = XiaoHongShuCrawler()
    crawler.custom_state = CustomIncrementalStateStore(
        "xhs",
        state_path=str(tmp_path / "xhs-search-state.json"),
        enabled=True,
        seen_ids_limit=3,
        logger=None,
    )

    class _FakeResult:
        def mappings(self) -> "_FakeResult":
            return self

        def all(self) -> list[dict[str, int | str]]:
            return [
                {"comment_id": "comment-3", "create_time": 303},
                {"comment_id": "comment-2", "create_time": 202},
                {"comment_id": "comment-1", "create_time": 101},
            ]

    class _FakeSession:
        async def execute(self, stmt):
            return _FakeResult()

    class _FakeSessionContext:
        async def __aenter__(self) -> _FakeSession:
            return _FakeSession()

        async def __aexit__(self, exc_type, exc, tb) -> bool:
            return False

    monkeypatch.setattr(xhs_core_module, "get_session", lambda: _FakeSessionContext())

    await crawler._seed_detail_state_from_db_comments("note-1")

    session = crawler.custom_state.begin_detail_session("note-1")

    assert session.state_hit is True
    assert session.existing_seen_comment_ids == ["comment-1", "comment-2", "comment-3"]
    assert session.existing_last_comment_ts == 303


@pytest.mark.asyncio
async def test_xhs_seed_detail_state_from_db_comments_skips_when_state_exists(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    crawler = XiaoHongShuCrawler()
    crawler.custom_state = CustomIncrementalStateStore(
        "xhs",
        state_path=str(tmp_path / "xhs-search-state.json"),
        enabled=True,
        seen_ids_limit=3,
        logger=None,
    )

    detail_session = crawler.custom_state.begin_detail_session("note-1")
    detail_session.recorded_comment_ids.extend(["existing-comment"])
    detail_session.recorded_comment_ts = 100
    await crawler.custom_state.save_detail_session(detail_session)

    class _UnexpectedSessionContext:
        async def __aenter__(self):
            raise AssertionError("database query should not happen when state already exists")

        async def __aexit__(self, exc_type, exc, tb) -> bool:
            return False

    monkeypatch.setattr(xhs_core_module, "get_session", lambda: _UnexpectedSessionContext())

    await crawler._seed_detail_state_from_db_comments("note-1")

    session = crawler.custom_state.begin_detail_session("note-1")

    assert session.state_hit is True
    assert session.existing_seen_comment_ids == ["existing-comment"]
    assert session.existing_last_comment_ts == 100


@pytest.mark.asyncio
async def test_xhs_open_entry_page_uses_domcontentloaded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    captured: dict[str, object] = {}

    class _FakePage:
        async def goto(self, url: str, wait_until: str = "load") -> None:
            captured["url"] = url
            captured["wait_until"] = wait_until

    async def _fake_warm_up_page(page, scene: str = "entry_warmup") -> float:
        captured["scene"] = scene
        return 0.0

    monkeypatch.setattr(utils, "warm_up_page", _fake_warm_up_page, raising=False)

    await crawler.open_entry_page(_FakePage())

    assert captured["url"] == crawler.index_url
    assert captured["wait_until"] == "domcontentloaded"
    assert captured["scene"] == "entry_warmup"


@pytest.mark.asyncio
async def test_xhs_open_entry_page_falls_back_when_domcontentloaded_times_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    goto_calls: list[tuple[str, str]] = []
    captured: dict[str, object] = {}

    class _FakePage:
        async def goto(self, url: str, wait_until: str = "load") -> None:
            goto_calls.append((url, wait_until))
            if wait_until == "domcontentloaded":
                raise PlaywrightTimeoutError("timeout")

    async def _fake_warm_up_page(page, scene: str = "entry_warmup") -> float:
        captured["scene"] = scene
        return 0.0

    monkeypatch.setattr(utils, "warm_up_page", _fake_warm_up_page, raising=False)

    await crawler.open_entry_page(_FakePage())

    assert goto_calls == [
        (crawler.index_url, "domcontentloaded"),
        (crawler.index_url, "commit"),
    ]
    assert captured["scene"] == "entry_warmup"


def test_xhs_launch_browser_prefers_system_browser_executable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()

    monkeypatch.setattr(config, "CUSTOM_BROWSER_PATH", "", raising=False)
    monkeypatch.setattr(
        xhs_core_module.BrowserLauncher,
        "detect_browser_paths",
        lambda self: ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"],
    )

    launch_options = crawler._get_standard_browser_launch_options()

    assert launch_options == {
        "executable_path": "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    }


@pytest.mark.asyncio
async def test_xhs_reconcile_tracked_note_comments_retries_incomplete_notes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    crawler._comment_reconcile_targets = {
        "note-1": {"xsec_token": "token-1", "comment_count": 3},
        "note-2": {"xsec_token": "token-2", "comment_count": 2},
        "note-3": {"xsec_token": "", "comment_count": 5},
        "note-4": {"xsec_token": "token-4", "comment_count": 0},
    }
    captured: dict[str, list[str]] = {}

    class _FakeResult:
        def mappings(self) -> "_FakeResult":
            return self

        def all(self) -> list[dict[str, int | str]]:
            return [
                {"note_id": "note-1", "local_comment_count": 1},
                {"note_id": "note-2", "local_comment_count": 2},
            ]

    class _FakeSession:
        async def execute(self, stmt):
            return _FakeResult()

    class _FakeSessionContext:
        async def __aenter__(self) -> _FakeSession:
            return _FakeSession()

        async def __aexit__(self, exc_type, exc, tb) -> bool:
            return False

    async def _fake_batch_get_note_comments(note_ids: list[str], xsec_tokens: list[str]) -> None:
        captured["note_ids"] = note_ids
        captured["xsec_tokens"] = xsec_tokens

    async def _fake_load_recent_incomplete_comment_targets() -> dict[str, dict[str, object]]:
        return {}

    monkeypatch.setattr(config, "ENABLE_GET_COMMENTS", True)
    monkeypatch.setattr(config, "SAVE_DATA_OPTION", "sqlite")
    monkeypatch.setattr(xhs_core_module, "get_session", lambda: _FakeSessionContext())
    monkeypatch.setattr(crawler, "_load_recent_incomplete_comment_targets", _fake_load_recent_incomplete_comment_targets)
    monkeypatch.setattr(crawler, "batch_get_note_comments", _fake_batch_get_note_comments)

    await crawler.reconcile_tracked_note_comments()

    assert captured["note_ids"] == ["note-1"]
    assert captured["xsec_tokens"] == ["token-1"]


@pytest.mark.asyncio
async def test_xhs_reconcile_tracked_note_comments_retries_until_complete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    crawler._comment_reconcile_targets = {
        "note-1": {"xsec_token": "token-1", "comment_count": 3},
    }
    query_results = [
        [{"note_id": "note-1", "local_comment_count": 1}],
        [{"note_id": "note-1", "local_comment_count": 2}],
        [{"note_id": "note-1", "local_comment_count": 3}],
    ]
    batch_calls: list[tuple[list[str], list[str]]] = []

    class _FakeResult:
        def __init__(self, rows: list[dict[str, int | str]]) -> None:
            self._rows = rows

        def mappings(self) -> "_FakeResult":
            return self

        def all(self) -> list[dict[str, int | str]]:
            return self._rows

    class _FakeSession:
        async def execute(self, stmt):
            return _FakeResult(query_results.pop(0))

    class _FakeSessionContext:
        async def __aenter__(self) -> _FakeSession:
            return _FakeSession()

        async def __aexit__(self, exc_type, exc, tb) -> bool:
            return False

    async def _fake_batch_get_note_comments(note_ids: list[str], xsec_tokens: list[str]) -> None:
        batch_calls.append((note_ids, xsec_tokens))

    async def _fake_load_recent_incomplete_comment_targets() -> dict[str, dict[str, object]]:
        return {}

    monkeypatch.setattr(config, "ENABLE_GET_COMMENTS", True)
    monkeypatch.setattr(config, "SAVE_DATA_OPTION", "sqlite")
    monkeypatch.setattr(xhs_core_module, "get_session", lambda: _FakeSessionContext())
    monkeypatch.setattr(crawler, "_load_recent_incomplete_comment_targets", _fake_load_recent_incomplete_comment_targets)
    monkeypatch.setattr(crawler, "batch_get_note_comments", _fake_batch_get_note_comments)

    await crawler.reconcile_tracked_note_comments()

    assert batch_calls == [
        (["note-1"], ["token-1"]),
        (["note-1"], ["token-1"]),
    ]


@pytest.mark.asyncio
async def test_xhs_reconcile_tracked_note_comments_repairs_recent_incomplete_db_targets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    batch_calls: list[tuple[list[str], list[str]]] = []
    local_comment_counts = [
        {"note-old": 0},
        {"note-old": 2},
    ]

    async def _fake_load_recent_incomplete_comment_targets() -> dict[str, dict[str, object]]:
        return {
            "note-old": {"xsec_token": "token-old", "comment_count": 2},
        }

    async def _fake_load_local_comment_counts(note_ids: list[str]) -> dict[str, int]:
        return local_comment_counts.pop(0)

    async def _fake_batch_get_note_comments(note_ids: list[str], xsec_tokens: list[str]) -> None:
        batch_calls.append((note_ids, xsec_tokens))

    monkeypatch.setattr(config, "ENABLE_GET_COMMENTS", True)
    monkeypatch.setattr(config, "SAVE_DATA_OPTION", "sqlite")
    monkeypatch.setattr(crawler, "_load_recent_incomplete_comment_targets", _fake_load_recent_incomplete_comment_targets)
    monkeypatch.setattr(crawler, "_load_local_comment_counts", _fake_load_local_comment_counts)
    monkeypatch.setattr(crawler, "batch_get_note_comments", _fake_batch_get_note_comments)

    await crawler.reconcile_tracked_note_comments()

    assert batch_calls == [
        (["note-old"], ["token-old"]),
    ]


@pytest.mark.asyncio
async def test_xhs_start_triggers_comment_reconciliation_after_primary_flow(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    execution_steps: list[str] = []

    class _FakeBrowserContext:
        async def add_init_script(self, path: str) -> None:
            return None

        async def new_page(self):
            return SimpleNamespace()

    class _FakePlaywrightContext:
        chromium = SimpleNamespace()

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb) -> bool:
            return False

    class _FakeClient:
        async def pong(self) -> bool:
            return True

    async def _fake_launch_browser(*args, **kwargs):
        return _FakeBrowserContext()

    async def _fake_open_entry_page(page) -> None:
        return None

    async def _fake_create_xhs_client(proxy) -> _FakeClient:
        return _FakeClient()

    async def _fake_search() -> None:
        execution_steps.append("search")

    async def _fake_reconcile() -> None:
        execution_steps.append("reconcile")

    monkeypatch.setattr(config, "PLATFORM", "xhs")
    monkeypatch.setattr(config, "CRAWLER_TYPE", "search")
    monkeypatch.setattr(config, "ENABLE_CDP_MODE", False)
    monkeypatch.setattr(xhs_core_module, "async_playwright", lambda: _FakePlaywrightContext())
    monkeypatch.setattr(crawler, "launch_browser", _fake_launch_browser)
    monkeypatch.setattr(crawler, "open_entry_page", _fake_open_entry_page)
    monkeypatch.setattr(crawler, "create_xhs_client", _fake_create_xhs_client)
    monkeypatch.setattr(crawler, "search", _fake_search)
    monkeypatch.setattr(crawler, "reconcile_tracked_note_comments", _fake_reconcile)

    await crawler.start()

    assert execution_steps == ["search", "reconcile"]
