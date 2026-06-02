# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tools/xhs_comment_backfill.py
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

import argparse
import asyncio
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

from playwright.async_api import Playwright, async_playwright
from sqlalchemy import func, select

# Add project root to sys.path for direct script execution.
project_root = Path(__file__).resolve().parents[1]
if str(project_root) not in sys.path:
    sys.path.append(str(project_root))

import config
from database import db
from database.db_session import get_session
from database.models import XhsNote, XhsNoteComment
from media_platform.xhs.core import XiaoHongShuCrawler
from media_platform.xhs.help import parse_note_info_from_note_url
from media_platform.xhs.login import XiaoHongShuLogin
from store import xhs as xhs_store
from proxy.proxy_ip_pool import create_ip_pool
from tools import utils
from tools.app_runner import run


SUPPORTED_DB_SAVE_OPTIONS = frozenset({"sqlite", "db", "postgres"})


@dataclass(slots=True)
class BackfillTarget:
    note_id: str
    title: str
    xsec_token: str
    xsec_source: str
    note_url: str
    remote_comment_count: int
    local_comment_count: int
    latest_activity_ts: int


def _get_row_value(row: Any, field: str, default: Any = None) -> Any:
    if isinstance(row, Mapping):
        return row.get(field, default)
    mapping = getattr(row, "_mapping", None)
    if isinstance(mapping, Mapping):
        return mapping.get(field, default)
    return getattr(row, field, default)


def _parse_int(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)

    normalized = str(value).strip()
    if not normalized or normalized.lower() in {"none", "null"}:
        return 0
    normalized = normalized.replace(",", "")
    try:
        return int(float(normalized))
    except ValueError:
        return 0


def _resolve_note_access_info(note_url: str, xsec_token: str) -> tuple[str, str]:
    normalized_token = str(xsec_token or "").strip()
    xsec_source = "pc_search"
    if normalized_token and normalized_token.lower() not in {"none", "null"}:
        resolved_token = normalized_token
    else:
        resolved_token = ""

    if note_url:
        try:
            note_info = parse_note_info_from_note_url(note_url)
            if note_info.xsec_token.strip():
                resolved_token = note_info.xsec_token.strip()
            if note_info.xsec_source.strip():
                xsec_source = note_info.xsec_source.strip()
        except ValueError:
            pass

    return resolved_token, xsec_source


def build_backfill_targets(
    rows: Sequence[Any],
    *,
    only_incomplete: bool = False,
    skip_recent_minutes: int = 0,
    now_ts_ms: Optional[int] = None,
) -> list[BackfillTarget]:
    targets: list[BackfillTarget] = []
    seen_note_ids: set[str] = set()
    effective_now_ts = now_ts_ms if now_ts_ms is not None else utils.get_current_timestamp()
    active_cutoff_ts = 0
    if skip_recent_minutes > 0:
        active_cutoff_ts = effective_now_ts - (skip_recent_minutes * 60 * 1000)

    for row in rows:
        note_id = str(_get_row_value(row, "note_id", "") or "").strip()
        if not note_id or note_id in seen_note_ids:
            continue

        title = str(_get_row_value(row, "title", "") or "").strip()
        note_url = str(_get_row_value(row, "note_url", "") or "").strip()
        xsec_token, xsec_source = _resolve_note_access_info(
            note_url=note_url,
            xsec_token=str(_get_row_value(row, "xsec_token", "") or ""),
        )
        remote_comment_count = _parse_int(_get_row_value(row, "comment_count", 0))
        local_comment_count = _parse_int(_get_row_value(row, "local_comment_count", 0))
        latest_activity_ts = max(
            _parse_int(_get_row_value(row, "note_last_modify_ts", 0)),
            _parse_int(_get_row_value(row, "comment_last_modify_ts", 0)),
        )

        if active_cutoff_ts and latest_activity_ts >= active_cutoff_ts:
            seen_note_ids.add(note_id)
            continue

        if only_incomplete and local_comment_count == remote_comment_count:
            seen_note_ids.add(note_id)
            continue

        if not xsec_token:
            utils.logger.warning(
                f"[xhs_comment_backfill.build_backfill_targets] Skip note without xsec_token: note_id={note_id}, note_url={note_url}"
            )
            seen_note_ids.add(note_id)
            continue

        targets.append(
            BackfillTarget(
                note_id=note_id,
                title=title,
                xsec_token=xsec_token,
                xsec_source=xsec_source,
                note_url=note_url,
                remote_comment_count=remote_comment_count,
                local_comment_count=local_comment_count,
                latest_activity_ts=latest_activity_ts,
            )
        )
        seen_note_ids.add(note_id)

    return targets


async def load_xhs_note_rows() -> list[Any]:
    async with get_session() as session:
        if session is None:
            raise RuntimeError(
                f"当前 SAVE_DATA_OPTION={config.SAVE_DATA_OPTION} 不支持数据库回补。"
            )

        stmt = (
            select(
                XhsNote.note_id.label("note_id"),
                XhsNote.title.label("title"),
                XhsNote.xsec_token.label("xsec_token"),
                XhsNote.note_url.label("note_url"),
                XhsNote.comment_count.label("comment_count"),
                XhsNote.last_modify_ts.label("note_last_modify_ts"),
                func.max(XhsNoteComment.last_modify_ts).label("comment_last_modify_ts"),
                func.count(func.distinct(XhsNoteComment.comment_id)).label("local_comment_count"),
            )
            .outerjoin(XhsNoteComment, XhsNote.note_id == XhsNoteComment.note_id)
            .group_by(XhsNote.id)
            .order_by(XhsNote.last_modify_ts.desc(), XhsNote.id.desc())
        )
        result = await session.execute(stmt)
        return list(result.mappings().all())


async def prepare_xhs_crawler(crawler: XiaoHongShuCrawler) -> Playwright:
    playwright_proxy_format, httpx_proxy_format = None, None
    if config.ENABLE_IP_PROXY:
        crawler.ip_proxy_pool = await create_ip_pool(
            config.IP_PROXY_POOL_COUNT,
            enable_validate_ip=True,
        )
        ip_proxy_info = await crawler.ip_proxy_pool.get_proxy()
        playwright_proxy_format, httpx_proxy_format = utils.format_proxy_info(ip_proxy_info)

    playwright = await async_playwright().start()
    if config.ENABLE_CDP_MODE:
        utils.logger.info("[xhs_comment_backfill.prepare_xhs_crawler] Launching browser using CDP mode")
        crawler.browser_context = await crawler.launch_browser_with_cdp(
            playwright,
            playwright_proxy_format,
            crawler.user_agent,
            headless=config.CDP_HEADLESS,
        )
    else:
        utils.logger.info("[xhs_comment_backfill.prepare_xhs_crawler] Launching browser using standard mode")
        chromium = playwright.chromium
        crawler.browser_context = await crawler.launch_browser(
            chromium,
            playwright_proxy_format,
            crawler.user_agent,
            headless=config.HEADLESS,
        )
        await crawler.browser_context.add_init_script(path="libs/stealth.min.js")

    crawler.context_page = await crawler.browser_context.new_page()
    await crawler.open_entry_page(crawler.context_page)
    crawler.xhs_client = await crawler.create_xhs_client(httpx_proxy_format)
    if not await crawler.xhs_client.pong():
        login_obj = XiaoHongShuLogin(
            login_type=config.LOGIN_TYPE,
            login_phone="",
            browser_context=crawler.browser_context,
            context_page=crawler.context_page,
            cookie_str=config.COOKIES,
        )
        await login_obj.begin()
        await crawler.xhs_client.update_cookies(browser_context=crawler.browser_context)
    return playwright


async def refresh_backfill_note_detail(
    crawler: XiaoHongShuCrawler,
    target: BackfillTarget,
    *,
    semaphore: asyncio.Semaphore,
) -> tuple[Optional[dict[str, Any]], Optional[int]]:
    note_detail = await crawler.get_note_detail_async_task(
        note_id=target.note_id,
        xsec_source=target.xsec_source or "pc_search",
        xsec_token=target.xsec_token,
        semaphore=semaphore,
    )
    if not note_detail:
        return None, None

    await xhs_store.update_xhs_note(note_detail)
    refreshed_comment_count = _parse_int(
        note_detail.get("interact_info", {}).get("comment_count", target.remote_comment_count)
    )
    return note_detail, refreshed_comment_count


def apply_runtime_config(args: argparse.Namespace) -> None:
    config.PLATFORM = "xhs"
    config.CRAWLER_TYPE = "detail"
    config.SAVE_DATA_OPTION = args.save_data_option
    config.ENABLE_CDP_MODE = args.enable_cdp_mode
    config.HEADLESS = args.headless
    config.CDP_HEADLESS = args.headless
    config.LOGIN_TYPE = args.login_type
    config.MAX_CONCURRENCY_NUM = args.max_concurrency_num
    config.ENABLE_GET_COMMENTS = True
    config.ENABLE_GET_SUB_COMMENTS = not args.disable_sub_comments
    config.ENABLE_INCREMENTAL_CUSTOM = False
    config.XHS_MAX_COMMENTS_COUNT_SINGLENOTES = args.max_comments
    config.CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES = args.max_comments


async def backfill_all_note_comments(args: argparse.Namespace) -> int:
    if args.save_data_option not in SUPPORTED_DB_SAVE_OPTIONS:
        supported = ", ".join(sorted(SUPPORTED_DB_SAVE_OPTIONS))
        raise ValueError(f"--save-data-option 仅支持 {supported}")

    rows = await load_xhs_note_rows()
    targets = build_backfill_targets(
        rows,
        only_incomplete=args.only_incomplete,
        skip_recent_minutes=args.skip_recent_minutes,
    )
    if args.limit and args.limit > 0:
        targets = targets[: args.limit]

    if not targets:
        utils.logger.info("[xhs_comment_backfill] 没有可回补的笔记")
        return 0

    utils.logger.info(
        "[xhs_comment_backfill] "
        f"准备回补 {len(targets)} 条笔记评论，only_incomplete={args.only_incomplete}，"
        f"max_comments={args.max_comments}，sub_comments={config.ENABLE_GET_SUB_COMMENTS}，"
        f"skip_recent_minutes={args.skip_recent_minutes}"
    )

    crawler = XiaoHongShuCrawler()
    playwright: Optional[Playwright] = None
    semaphore = asyncio.Semaphore(config.MAX_CONCURRENCY_NUM)
    detail_semaphore = asyncio.Semaphore(config.MAX_CONCURRENCY_NUM)
    success_count = 0
    failed_count = 0

    try:
        playwright = await prepare_xhs_crawler(crawler)
        for index, target in enumerate(targets, start=1):
            title_preview = target.title or target.note_id
            utils.logger.info(
                "[xhs_comment_backfill] "
                f"[{index}/{len(targets)}] 回补评论 note_id={target.note_id}, "
                f"remote_comment_count={target.remote_comment_count}, "
                f"local_comment_count={target.local_comment_count}, "
                f"latest_activity_ts={target.latest_activity_ts}, title={title_preview}"
            )
            try:
                refreshed_note_detail, refreshed_comment_count = await refresh_backfill_note_detail(
                    crawler,
                    target,
                    semaphore=detail_semaphore,
                )
                if refreshed_note_detail is None or refreshed_comment_count is None:
                    failed_count += 1
                    utils.logger.warning(
                        "[xhs_comment_backfill] "
                        f"Skip comment fetch because note detail refresh failed, note_id={target.note_id}"
                    )
                    continue
                if target.local_comment_count < refreshed_comment_count:
                    await crawler.get_comments(target.note_id, target.xsec_token, semaphore)
                else:
                    utils.logger.info(
                        "[xhs_comment_backfill] "
                        f"Skip comment fetch after note refresh, note_id={target.note_id}, "
                        f"refreshed_comment_count={refreshed_comment_count}, "
                        f"local_comment_count={target.local_comment_count}"
                    )
                success_count += 1
            except Exception as exc:
                failed_count += 1
                utils.logger.exception(
                    f"[xhs_comment_backfill] 回补评论失败 note_id={target.note_id}: {exc}"
                )
    finally:
        if crawler:
            try:
                await crawler.close()
            except Exception as exc:
                utils.logger.warning(f"[xhs_comment_backfill] 关闭浏览器失败: {exc}")
        if playwright:
            await playwright.stop()

    utils.logger.info(
        f"[xhs_comment_backfill] 回补完成 success={success_count}, failed={failed_count}, total={len(targets)}"
    )
    return len(targets)


async def run_backfill_loop(args: argparse.Namespace) -> None:
    poll_interval_seconds = max(1, int(args.poll_interval_seconds or 0))
    round_index = 0
    while True:
        round_index += 1
        utils.logger.info(f"[xhs_comment_backfill] 开始第 {round_index} 轮后台回补")
        processed_count = await backfill_all_note_comments(args)
        if args.run_once:
            return

        utils.logger.info(
            "[xhs_comment_backfill] "
            f"第 {round_index} 轮结束，processed={processed_count}，"
            f"{poll_interval_seconds}s 后继续巡检"
        )
        await asyncio.sleep(poll_interval_seconds)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="回补数据库中全部小红书笔记的评论",
    )
    parser.add_argument(
        "--save-data-option",
        default=config.SAVE_DATA_OPTION,
        choices=sorted(SUPPORTED_DB_SAVE_OPTIONS),
        help="数据库存储类型",
    )
    parser.add_argument(
        "--only-incomplete",
        dest="only_incomplete",
        action="store_true",
        default=True,
        help="只回补本地评论数少于 note.comment_count 的笔记，默认开启",
    )
    parser.add_argument(
        "--include-complete",
        dest="only_incomplete",
        action="store_false",
        help="包含本地评论已完整的笔记，做全量重刷",
    )
    parser.add_argument(
        "--skip-recent-minutes",
        type=int,
        default=0,
        help="跳过最近 N 分钟内仍有写入的笔记，避免和在线采集重复处理；默认 0 表示不跳过",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="最多处理多少条笔记，0 表示不限制",
    )
    parser.add_argument(
        "--max-comments",
        type=int,
        default=0,
        help="每条笔记抓取的一级评论上限，0 表示抓取全部",
    )
    parser.add_argument(
        "--max-concurrency-num",
        type=int,
        default=config.MAX_CONCURRENCY_NUM,
        help="评论抓取并发数，默认沿用当前配置",
    )
    parser.add_argument(
        "--headless",
        dest="headless",
        action="store_true",
        default=True,
        help="以 headless 模式启动浏览器，默认开启",
    )
    parser.add_argument(
        "--show-browser",
        dest="headless",
        action="store_false",
        help="显示浏览器窗口，便于人工观察回补过程",
    )
    parser.add_argument(
        "--enable-cdp-mode",
        action="store_true",
        help="启用 CDP 模式；默认关闭，避免和在线采集争用 CDP 浏览器",
    )
    parser.add_argument(
        "--login-type",
        default=config.LOGIN_TYPE,
        choices=("qrcode", "phone", "cookie"),
        help="登录方式",
    )
    parser.add_argument(
        "--disable-sub-comments",
        action="store_true",
        help="禁用二级评论抓取",
    )
    parser.add_argument(
        "--poll-interval-seconds",
        type=int,
        default=30,
        help="后台常驻模式下，两轮巡检之间的间隔秒数，默认 30",
    )
    parser.add_argument(
        "--run-once",
        action="store_true",
        help="只执行一轮回补后退出",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = parse_args(argv)
    apply_runtime_config(args)

    async def _app_main() -> None:
        await run_backfill_loop(args)

    async def _app_cleanup() -> None:
        if config.SAVE_DATA_OPTION in SUPPORTED_DB_SAVE_OPTIONS:
            await db.close()

    run(_app_main, _app_cleanup, cleanup_timeout_seconds=15.0)


if __name__ == "__main__":
    main()
