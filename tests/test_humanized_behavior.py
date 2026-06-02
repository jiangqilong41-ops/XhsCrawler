# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tests/test_humanized_behavior.py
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

import asyncio
from types import SimpleNamespace

import pytest

import config
from media_platform.xhs.exception import DataFetchError
from media_platform.tieba.client import BaiduTieBaClient
from media_platform.xhs.core import XiaoHongShuCrawler
from tools import utils


def test_humanized_behavior_config_is_exposed() -> None:
    assert hasattr(config, "ENABLE_HUMANIZED_BEHAVIOR")
    assert hasattr(config, "HUMANIZED_STRATEGY")
    assert hasattr(config, "HUMAN_DELAY_PROFILE")


def test_utils_exposes_humanized_helpers() -> None:
    assert callable(getattr(utils, "get_scene_delay_seconds", None))
    assert callable(getattr(utils, "sleep_for_scene", None))
    assert callable(getattr(utils, "warm_up_page", None))
    assert callable(getattr(utils, "rest_between_batches", None))


def test_get_scene_delay_seconds_uses_fixed_fallback_when_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    delay_fn = getattr(utils, "get_scene_delay_seconds", None)
    assert callable(delay_fn)

    monkeypatch.setattr(config, "ENABLE_HUMANIZED_BEHAVIOR", False)
    monkeypatch.setattr(config, "CRAWLER_MAX_SLEEP_SEC", 2)

    assert delay_fn("search_page") == 2


@pytest.mark.asyncio
async def test_xhs_comment_flow_uses_humanized_comment_scene(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    captured: dict[str, object] = {}

    async def _fake_get_note_all_comments(**kwargs) -> None:
        captured["crawl_interval"] = kwargs["crawl_interval"]

    async def _fake_sleep_for_scene(scene: str, reason: str = "") -> float:
        captured["sleep_scene"] = scene
        captured["sleep_reason"] = reason
        return 7.5

    crawler.xhs_client = SimpleNamespace(get_note_all_comments=_fake_get_note_all_comments)

    monkeypatch.setattr(config, "ENABLE_GET_COMMENTS", True)
    monkeypatch.setattr(config, "CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES", 10)
    monkeypatch.setattr(utils, "get_scene_delay_seconds", lambda scene: 7.5, raising=False)
    monkeypatch.setattr(utils, "sleep_for_scene", _fake_sleep_for_scene, raising=False)

    await crawler.get_comments("note-1", "token-1", asyncio.Semaphore(1))

    assert captured["crawl_interval"] == 7.5
    assert captured["sleep_scene"] == "before_comments"


@pytest.mark.asyncio
async def test_xhs_batch_comment_flow_skips_failed_note(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crawler = XiaoHongShuCrawler()
    captured: list[tuple[str, str]] = []

    async def _fake_get_comments(note_id: str, xsec_token: str, semaphore) -> None:
        if note_id == "note-1":
            raise DataFetchError("comment api failed")
        captured.append((note_id, xsec_token))

    monkeypatch.setattr(config, "ENABLE_GET_COMMENTS", True)
    monkeypatch.setattr(crawler, "get_comments", _fake_get_comments)

    await crawler.batch_get_note_comments(
        ["note-1", "note-2"],
        ["token-1", "token-2"],
    )

    assert captured == [("note-2", "token-2")]


@pytest.mark.asyncio
async def test_tieba_keyword_fetch_uses_search_page_warmup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    class _FakePage:
        async def goto(self, url: str, wait_until: str = "domcontentloaded") -> None:
            captured["goto_url"] = url
            captured["wait_until"] = wait_until

        async def content(self) -> str:
            return "<html></html>"

    async def _fake_warm_up_page(page, scene: str = "entry_warmup") -> None:
        captured["warmup_scene"] = scene

    client = BaiduTieBaClient(
        timeout=10,
        headers={"User-Agent": "pytest", "Cookie": ""},
        playwright_page=_FakePage(),
    )

    monkeypatch.setattr(client._page_extractor, "extract_search_note_list", lambda content: [])
    monkeypatch.setattr(utils, "warm_up_page", _fake_warm_up_page, raising=False)

    await client.get_notes_by_keyword("pytest-keyword")

    assert captured["warmup_scene"] == "search_page"
