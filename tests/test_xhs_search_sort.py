# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tests/test_xhs_search_sort.py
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

from types import SimpleNamespace

import pytest

import config
from media_platform.xhs.core import XiaoHongShuCrawler
from media_platform.xhs.field import SearchSortType
from media_platform.xhs import core as xhs_core_module
from tools import utils


def _note_ids(count: int) -> list[str]:
    return [f"note-{index}" for index in range(count)]


def test_xhs_search_keeps_popular_sort_when_duplicates_are_below_threshold() -> None:
    crawler = XiaoHongShuCrawler()

    next_sort = crawler._get_next_search_sort(  # type: ignore[attr-defined]
        current_sort=SearchSortType.MOST_POPULAR,
        note_ids=_note_ids(10),
        existing_count=5,
    )

    assert next_sort is SearchSortType.MOST_POPULAR


def test_xhs_search_switches_to_latest_when_popular_results_repeat_too_much() -> None:
    crawler = XiaoHongShuCrawler()

    next_sort = crawler._get_next_search_sort(  # type: ignore[attr-defined]
        current_sort=SearchSortType.MOST_POPULAR,
        note_ids=_note_ids(10),
        existing_count=6,
    )

    assert next_sort is SearchSortType.LATEST


def test_xhs_search_does_not_switch_when_auto_switch_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    monkeypatch.setattr(config, "ENABLE_XHS_SEARCH_SORT_AUTO_SWITCH", False, raising=False)

    next_sort = crawler._get_next_search_sort(  # type: ignore[attr-defined]
        current_sort=SearchSortType.MOST_POPULAR,
        note_ids=_note_ids(10),
        existing_count=10,
    )

    assert next_sort is SearchSortType.MOST_POPULAR


def test_xhs_search_does_not_switch_again_after_latest_is_enabled() -> None:
    crawler = XiaoHongShuCrawler()

    next_sort = crawler._get_next_search_sort(  # type: ignore[attr-defined]
        current_sort=SearchSortType.LATEST,
        note_ids=_note_ids(10),
        existing_count=10,
    )

    assert next_sort is SearchSortType.LATEST


@pytest.mark.asyncio
async def test_xhs_search_retries_same_page_with_latest_sort_when_popular_results_repeat(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    requested_sorts: list[SearchSortType] = []

    async def _fake_get_note_by_keyword(**kwargs):
        requested_sorts.append(kwargs["sort"])
        if kwargs["sort"] is SearchSortType.MOST_POPULAR:
            return {
                "has_more": True,
                "items": [
                    {"id": f"note-{index}", "xsec_source": "pc_search", "xsec_token": f"token-{index}"}
                    for index in range(10)
                ],
            }
        return {"has_more": True, "items": []}

    async def _fake_sleep_for_scene(scene: str, reason: str = "") -> float:
        return 0.0

    async def _fake_batch_get_note_comments(note_ids, xsec_tokens) -> None:
        return None

    monkeypatch.setattr(config, "KEYWORDS", "pytest-keyword")
    monkeypatch.setattr(config, "START_PAGE", 1)
    monkeypatch.setattr(config, "CRAWLER_MAX_NOTES_COUNT", 20)
    monkeypatch.setattr(config, "MAX_CONCURRENCY_NUM", 1)
    monkeypatch.setattr(config, "SORT_TYPE", "popularity_descending")
    async def _fake_count_existing_search_results(note_ids: list[str]) -> int:
        return 6

    monkeypatch.setattr(
        crawler,
        "xhs_client",
        SimpleNamespace(get_note_by_keyword=_fake_get_note_by_keyword),
        raising=False,
    )
    monkeypatch.setattr(crawler, "_count_existing_search_results", _fake_count_existing_search_results)
    monkeypatch.setattr(crawler, "batch_get_note_comments", _fake_batch_get_note_comments)
    monkeypatch.setattr(utils, "sleep_for_scene", _fake_sleep_for_scene, raising=False)

    await crawler.search()

    assert requested_sorts == [
        SearchSortType.MOST_POPULAR,
        SearchSortType.LATEST,
    ]


@pytest.mark.asyncio
async def test_xhs_search_processes_last_page_items_when_has_more_is_false(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    stored_note_ids: list[str] = []
    captured_comment_batches: list[list[str]] = []

    async def _fake_get_note_by_keyword(**kwargs):
        return {
            "has_more": False,
            "items": [
                {
                    "id": "note-last-page",
                    "xsec_source": "pc_search",
                    "xsec_token": "token-last-page",
                }
            ],
        }

    async def _fake_get_note_detail_async_task(**kwargs):
        return {
            "note_id": kwargs["note_id"],
            "xsec_token": kwargs["xsec_token"],
        }

    async def _fake_update_xhs_note(note_detail):
        stored_note_ids.append(note_detail["note_id"])

    async def _fake_batch_get_note_comments(note_ids, xsec_tokens) -> None:
        captured_comment_batches.append(note_ids)

    async def _fake_sleep_for_scene(scene: str, reason: str = "") -> float:
        return 0.0

    async def _fake_get_notice_media(note_detail) -> None:
        return None

    async def _fake_count_existing_search_results(note_ids: list[str]) -> int:
        return 0

    monkeypatch.setattr(config, "KEYWORDS", "pytest-keyword")
    monkeypatch.setattr(config, "START_PAGE", 1)
    monkeypatch.setattr(config, "CRAWLER_MAX_NOTES_COUNT", 20)
    monkeypatch.setattr(config, "MAX_CONCURRENCY_NUM", 1)
    monkeypatch.setattr(config, "SORT_TYPE", "popularity_descending")
    monkeypatch.setattr(
        crawler,
        "xhs_client",
        SimpleNamespace(get_note_by_keyword=_fake_get_note_by_keyword),
        raising=False,
    )
    monkeypatch.setattr(crawler, "get_note_detail_async_task", _fake_get_note_detail_async_task)
    monkeypatch.setattr(crawler, "_count_existing_search_results", _fake_count_existing_search_results)
    monkeypatch.setattr(crawler, "batch_get_note_comments", _fake_batch_get_note_comments)
    monkeypatch.setattr(crawler, "get_notice_media", _fake_get_notice_media)
    monkeypatch.setattr(utils, "sleep_for_scene", _fake_sleep_for_scene, raising=False)
    monkeypatch.setattr(xhs_core_module.xhs_store, "update_xhs_note", _fake_update_xhs_note)

    await crawler.search()

    assert stored_note_ids == ["note-last-page"]
    assert captured_comment_batches == [["note-last-page"]]
