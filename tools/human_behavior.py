# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tools/human_behavior.py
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
import logging
import random
from typing import Any, Dict, Mapping, Optional, Tuple

import config

logger = logging.getLogger("MediaCrawler")

SceneDelayRange = Tuple[float, float]

__all__ = [
    "get_scene_delay_seconds",
    "rest_between_batches",
    "sleep_for_scene",
    "warm_up_page",
]


def _is_scene_profile(profile: Any) -> bool:
    return isinstance(profile, Mapping) and all(
        isinstance(value, (list, tuple)) and len(value) == 2 for value in profile.values()
    )


def _get_active_scene_profile() -> Dict[str, SceneDelayRange]:
    profile_root = getattr(config, "HUMAN_DELAY_PROFILE", {})
    if not isinstance(profile_root, Mapping):
        return {}

    if _is_scene_profile(profile_root):
        return dict(profile_root)

    strategy = getattr(config, "HUMANIZED_STRATEGY", "balanced")
    profile = profile_root.get(strategy, profile_root.get("balanced", {}))
    if not _is_scene_profile(profile):
        return {}

    return dict(profile)


def _normalize_scene_range(scene_range: Any) -> Optional[SceneDelayRange]:
    if not isinstance(scene_range, (list, tuple)) or len(scene_range) != 2:
        return None

    try:
        start = float(scene_range[0])
        end = float(scene_range[1])
    except (TypeError, ValueError):
        return None

    start = max(start, 0.0)
    end = max(end, 0.0)
    if start > end:
        start, end = end, start
    return start, end


def get_scene_delay_seconds(scene: str) -> float:
    """根据场景返回等待秒数；关闭人体化模式时退回旧固定间隔。"""
    fixed_delay = float(getattr(config, "CRAWLER_MAX_SLEEP_SEC", 0))
    if not getattr(config, "ENABLE_HUMANIZED_BEHAVIOR", False):
        return fixed_delay

    profile = _get_active_scene_profile()
    scene_range = _normalize_scene_range(profile.get(scene) or profile.get("default"))
    if scene_range is None:
        return fixed_delay

    if scene_range[0] == scene_range[1]:
        return round(scene_range[0], 2)
    return round(random.uniform(*scene_range), 2)


async def sleep_for_scene(scene: str, reason: str = "") -> float:
    """按场景休眠，并输出统一日志。"""
    delay_seconds = get_scene_delay_seconds(scene)
    extra = f", reason={reason}" if reason else ""
    logger.info(
        f"[human_behavior.sleep_for_scene] scene={scene}, sleep={delay_seconds:.2f}s{extra}"
    )
    await asyncio.sleep(delay_seconds)
    return delay_seconds


async def rest_between_batches(scene: str = "batch_rest") -> float:
    """用于跨批次、跨分页的长停顿。"""
    return await sleep_for_scene(scene, reason="batch_rest")


async def _scroll_page(page: Any, offset: int) -> None:
    evaluate = getattr(page, "evaluate", None)
    if not callable(evaluate):
        return

    try:
        await evaluate(
            "(offset) => window.scrollBy({ top: offset, left: 0, behavior: 'smooth' })",
            offset,
        )
    except Exception as exc:  # pragma: no cover - 浏览器能力不一致时静默降级
        logger.debug(
            f"[human_behavior._scroll_page] scroll skipped, offset={offset}, err={exc}"
        )


async def warm_up_page(page: Any, scene: str = "entry_warmup") -> float:
    """轻量页面预热：首屏停留 + 1~2 次小幅滚动 + 阅读停留。"""
    delay_seconds = get_scene_delay_seconds(scene)
    logger.info(
        f"[human_behavior.warm_up_page] scene={scene}, total={delay_seconds:.2f}s"
    )

    if page is None or delay_seconds <= 0:
        return delay_seconds

    if not getattr(config, "ENABLE_HUMANIZED_BEHAVIOR", False):
        await asyncio.sleep(delay_seconds)
        return delay_seconds

    initial_pause = min(max(delay_seconds * 0.35, 1.2), delay_seconds)
    scroll_count = 2 if delay_seconds >= 12 else 1
    scroll_pause = 0.0
    if scroll_count > 0:
        scroll_pause = max((delay_seconds - initial_pause) / (scroll_count + 1), 0.8)

    await asyncio.sleep(initial_pause)

    elapsed = initial_pause
    for index in range(scroll_count):
        base_offset = random.randint(180, 360)
        if index == 1:
            base_offset = random.randint(120, 260)
        await _scroll_page(page, base_offset)
        await asyncio.sleep(scroll_pause)
        elapsed += scroll_pause

    final_pause = max(delay_seconds - elapsed, 0.0)
    if final_pause > 0:
        await asyncio.sleep(final_pause)

    return delay_seconds
