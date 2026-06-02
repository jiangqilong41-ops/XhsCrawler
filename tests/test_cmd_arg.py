# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tests/test_cmd_arg.py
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

import pytest

import cmd_arg
import config


def test_xhs_specified_note_comment_strategy_defaults() -> None:
    assert config.XHS_SPECIFIED_NOTE_INITIAL_FULL_COMMENTS is True
    assert config.XHS_SPECIFIED_NOTE_FORCE_FULL_COMMENTS is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("argv", "config_name", "expected"),
    [
        (
            ["--platform", "zhihu", "--type", "detail", "--specified_id", "https://example.com/zhihu/detail"],
            "ZHIHU_SPECIFIED_ID_LIST",
            ["https://example.com/zhihu/detail"],
        ),
        (
            ["--platform", "zhihu", "--type", "creator", "--creator_id", "https://example.com/zhihu/creator"],
            "ZHIHU_CREATOR_URL_LIST",
            ["https://example.com/zhihu/creator"],
        ),
        (
            ["--platform", "tieba", "--type", "detail", "--specified_id", "123456"],
            "TIEBA_SPECIFIED_ID_LIST",
            ["123456"],
        ),
        (
            ["--platform", "tieba", "--type", "creator", "--creator_id", "https://example.com/tieba/creator"],
            "TIEBA_CREATOR_URL_LIST",
            ["https://example.com/tieba/creator"],
        ),
    ],
)
async def test_parse_cmd_overrides_platform_specific_custom_targets(
    monkeypatch: pytest.MonkeyPatch,
    argv: list[str],
    config_name: str,
    expected: list[str],
) -> None:
    monkeypatch.setattr(config, config_name, ["default-value"], raising=False)

    await cmd_arg.parse_cmd(argv)

    assert getattr(config, config_name) == expected


@pytest.mark.asyncio
async def test_parse_cmd_overrides_humanized_behavior_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "ENABLE_HUMANIZED_BEHAVIOR", True)
    monkeypatch.setattr(config, "HUMANIZED_STRATEGY", "balanced")

    await cmd_arg.parse_cmd(
        [
            "--enable_humanized_behavior",
            "false",
            "--humanized_strategy",
            "cautious",
        ]
    )

    assert config.ENABLE_HUMANIZED_BEHAVIOR is False
    assert config.HUMANIZED_STRATEGY == "cautious"


@pytest.mark.asyncio
async def test_parse_cmd_overrides_xhs_comment_limit_when_explicit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "XHS_MAX_COMMENTS_COUNT_SINGLENOTES", 0, raising=False)

    await cmd_arg.parse_cmd(
        [
            "--platform",
            "xhs",
            "--max_comments_count_singlenotes",
            "50",
        ]
    )

    assert config.XHS_MAX_COMMENTS_COUNT_SINGLENOTES == 50
