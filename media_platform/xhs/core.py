# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/media_platform/xhs/core.py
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
import os
import random
from asyncio import Task
from typing import Dict, List, Optional, Set

from playwright.async_api import (
    BrowserContext,
    BrowserType,
    Page,
    Playwright,
    TimeoutError as PlaywrightTimeoutError,
    async_playwright,
)
from sqlalchemy import func, select
from tenacity import RetryError

import config
from base.base_crawler import AbstractCrawler
from database.db_session import get_session
from database.models import XhsNote, XhsNoteComment
from model.m_xiaohongshu import NoteUrlInfo, CreatorUrlInfo
from proxy.proxy_ip_pool import IpInfoModel, create_ip_pool
from store import xhs as xhs_store
from tools.custom_incremental_state import (
    CustomIncrementalStateStore,
    get_object_value,
    normalize_timestamp,
)
from tools import utils
from tools.cdp_browser import CDPBrowserManager
from tools.browser_launcher import BrowserLauncher
from var import crawler_type_var, source_keyword_var

from .client import XiaoHongShuClient
from .exception import DataFetchError, NoteNotFoundError
from .field import SearchSortType
from .help import parse_note_info_from_note_url, parse_creator_info_from_url, get_search_id
from .login import XiaoHongShuLogin


SEARCH_SORT_DUPLICATE_CHECK_SAVE_OPTIONS = frozenset({"db", "sqlite", "postgres"})
COMMENT_RECONCILE_SAVE_OPTIONS = frozenset({"db", "sqlite", "postgres"})
SEARCH_COMMENT_STRATEGY_SAVE_OPTIONS = frozenset({"db", "sqlite", "postgres"})


class XiaoHongShuCrawler(AbstractCrawler):
    context_page: Page
    xhs_client: XiaoHongShuClient
    browser_context: BrowserContext
    cdp_manager: Optional[CDPBrowserManager]

    def __init__(self) -> None:
        self.index_url = "https://www.xiaohongshu.com"
        # self.user_agent = utils.get_user_agent()
        self.user_agent = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        self.cdp_manager = None
        self.ip_proxy_pool = None  # Proxy IP pool for automatic proxy refresh
        self._comment_reconcile_targets: Dict[str, Dict[str, object]] = {}
        self.custom_state = CustomIncrementalStateStore(
            "xhs",
            state_path=config.CRAWL_STATE_PATH,
            enabled=config.ENABLE_INCREMENTAL_CUSTOM,
            seen_ids_limit=config.INCREMENTAL_SEEN_IDS_LIMIT,
            logger=utils.logger,
        )

    async def start(self) -> None:
        playwright_proxy_format, httpx_proxy_format = None, None
        if config.ENABLE_IP_PROXY:
            self.ip_proxy_pool = await create_ip_pool(config.IP_PROXY_POOL_COUNT, enable_validate_ip=True)
            ip_proxy_info: IpInfoModel = await self.ip_proxy_pool.get_proxy()
            playwright_proxy_format, httpx_proxy_format = utils.format_proxy_info(ip_proxy_info)

        async with async_playwright() as playwright:
            # Choose launch mode based on configuration
            if config.ENABLE_CDP_MODE:
                utils.logger.info("[XiaoHongShuCrawler] Launching browser using CDP mode")
                self.browser_context = await self.launch_browser_with_cdp(
                    playwright,
                    playwright_proxy_format,
                    self.user_agent,
                    headless=config.CDP_HEADLESS,
                )
            else:
                utils.logger.info("[XiaoHongShuCrawler] Launching browser using standard mode")
                # Launch a browser context.
                chromium = playwright.chromium
                self.browser_context = await self.launch_browser(
                    chromium,
                    playwright_proxy_format,
                    self.user_agent,
                    headless=config.HEADLESS,
                )
                # stealth.min.js is a js script to prevent the website from detecting the crawler.
                await self.browser_context.add_init_script(path="libs/stealth.min.js")

            self.context_page = await self.browser_context.new_page()
            await self.open_entry_page(self.context_page)

            # Create a client to interact with the Xiaohongshu website.
            self.xhs_client = await self.create_xhs_client(httpx_proxy_format)
            if not await self.xhs_client.pong():
                login_obj = XiaoHongShuLogin(
                    login_type=config.LOGIN_TYPE,
                    login_phone="",  # input your phone number
                    browser_context=self.browser_context,
                    context_page=self.context_page,
                    cookie_str=config.COOKIES,
                )
                await login_obj.begin()
                await self.xhs_client.update_cookies(browser_context=self.browser_context)

            crawler_type_var.set(config.CRAWLER_TYPE)
            if config.CRAWLER_TYPE == "search":
                # Search for notes and retrieve their comment information.
                await self.search()
            elif config.CRAWLER_TYPE == "detail":
                # Get the information and comments of the specified post
                await self.get_specified_notes()
            elif config.CRAWLER_TYPE == "creator":
                # Get creator's information and their notes and comments
                await self.get_creators_and_notes()
            else:
                pass

            await self.reconcile_tracked_note_comments()

            utils.logger.info("[XiaoHongShuCrawler.start] Xhs Crawler finished ...")

    async def search(self) -> None:
        """Search for notes and retrieve their comment information."""
        utils.logger.info("[XiaoHongShuCrawler.search] Begin search Xiaohongshu keywords")
        xhs_limit_count = 20  # Xiaohongshu limit page fixed value
        if config.CRAWLER_MAX_NOTES_COUNT < xhs_limit_count:
            config.CRAWLER_MAX_NOTES_COUNT = xhs_limit_count
        start_page = config.START_PAGE
        for keyword in config.KEYWORDS.split(","):
            search_sort = self._resolve_search_sort()
            source_keyword_var.set(keyword)
            utils.logger.info(f"[XiaoHongShuCrawler.search] Current search keyword: {keyword}")
            page = 1
            search_id = get_search_id()
            while (page - start_page + 1) * xhs_limit_count <= config.CRAWLER_MAX_NOTES_COUNT:
                if page < start_page:
                    utils.logger.info(f"[XiaoHongShuCrawler.search] Skip page {page}")
                    page += 1
                    continue

                try:
                    utils.logger.info(f"[XiaoHongShuCrawler.search] search Xiaohongshu keyword: {keyword}, page: {page}")
                    notes_res = await self.xhs_client.get_note_by_keyword(
                        keyword=keyword,
                        search_id=search_id,
                        page=page,
                        sort=search_sort,
                    )
                    utils.logger.info(f"[XiaoHongShuCrawler.search] Search notes response: {notes_res}")
                    if not notes_res:
                        utils.logger.info("[XiaoHongShuCrawler.search] No more content!")
                        break
                    has_more = bool(notes_res.get("has_more", False))
                    search_items = [
                        post_item
                        for post_item in notes_res.get("items", {})
                        if post_item.get("model_type") not in ("rec_query", "hot_query")
                    ]
                    search_result_note_ids = [
                        str(post_item.get("id")).strip()
                        for post_item in search_items
                        if str(post_item.get("id", "")).strip()
                    ]
                    existing_count = await self._count_existing_search_results(search_result_note_ids)
                    existing_note_ids: Set[str] = set()
                    local_comment_counts: Dict[str, int] = {}
                    if self._should_use_search_comment_db_strategy():
                        existing_note_ids = await self._load_existing_search_note_ids(search_result_note_ids)
                        local_comment_counts = await self._load_local_comment_counts(search_result_note_ids)
                    next_sort = self._get_next_search_sort(
                        current_sort=search_sort,
                        note_ids=search_result_note_ids,
                        existing_count=existing_count,
                    )
                    if next_sort is not search_sort:
                        utils.logger.info(
                            "[XiaoHongShuCrawler.search] "
                            f"Switch search sort from {search_sort.value} to {next_sort.value} "
                            f"for keyword {keyword}, page {page}, existing_count={existing_count}, "
                            f"total={len(search_result_note_ids)}"
                        )
                        search_sort = next_sort
                        continue
                    semaphore = asyncio.Semaphore(config.MAX_CONCURRENCY_NUM)
                    task_list = [
                        self.get_note_detail_async_task(
                            note_id=post_item.get("id"),
                            xsec_source=post_item.get("xsec_source"),
                            xsec_token=post_item.get("xsec_token"),
                            semaphore=semaphore,
                        ) for post_item in search_items
                    ]
                    note_details = await asyncio.gather(*task_list)
                    for note_detail in note_details:
                        if note_detail:
                            await xhs_store.update_xhs_note(note_detail)
                            await self.get_notice_media(note_detail)
                            self._track_comment_reconcile_target(note_detail)
                    page += 1
                    utils.logger.info(f"[XiaoHongShuCrawler.search] Note details: {note_details}")
                    await self._dispatch_search_note_comments(
                        note_details=note_details,
                        existing_note_ids=existing_note_ids,
                        local_comment_counts=local_comment_counts,
                    )

                    await utils.sleep_for_scene(
                        "search_page",
                        reason=f"xhs search page {page - 1}",
                    )
                    if not has_more:
                        utils.logger.info("[XiaoHongShuCrawler.search] No more content!")
                        break
                except DataFetchError:
                    utils.logger.error("[XiaoHongShuCrawler.search] Get note detail error")
                    break

    def _resolve_search_sort(self) -> SearchSortType:
        if config.SORT_TYPE != "":
            return SearchSortType(config.SORT_TYPE)
        return SearchSortType.GENERAL

    def _get_next_search_sort(
        self,
        *,
        current_sort: SearchSortType,
        note_ids: List[str],
        existing_count: int,
    ) -> SearchSortType:
        if not getattr(config, "ENABLE_XHS_SEARCH_SORT_AUTO_SWITCH", True):
            return current_sort
        if current_sort is not SearchSortType.MOST_POPULAR:
            return current_sort
        if not note_ids:
            return current_sort
        duplicate_ratio = existing_count / len(note_ids)
        duplicate_ratio_threshold = float(
            getattr(config, "XHS_SEARCH_SORT_SWITCH_DUPLICATE_RATIO", 0.6)
        )
        min_existing_count = int(
            getattr(config, "XHS_SEARCH_SORT_SWITCH_MIN_EXISTING_COUNT", 6)
        )
        if (
            existing_count >= min_existing_count
            and duplicate_ratio >= duplicate_ratio_threshold
        ):
            return SearchSortType.LATEST
        return current_sort

    @staticmethod
    def _should_use_search_comment_db_strategy() -> bool:
        return config.SAVE_DATA_OPTION in SEARCH_COMMENT_STRATEGY_SAVE_OPTIONS

    async def _load_existing_search_note_ids(self, note_ids: List[str]) -> Set[str]:
        if not self._should_use_search_comment_db_strategy():
            return set()

        normalized_note_ids = [
            note_id.strip()
            for note_id in note_ids
            if isinstance(note_id, str) and note_id.strip()
        ]
        if not normalized_note_ids:
            return set()

        async with get_session() as session:
            if session is None:
                return set()
            stmt = select(XhsNote.note_id).where(XhsNote.note_id.in_(normalized_note_ids))
            result = await session.execute(stmt)
            return {
                str(note_id).strip()
                for note_id in result.scalars().all()
                if str(note_id).strip()
            }

    def _resolve_search_comment_strategy(
        self,
        note_id: str,
        existing_note_ids: Set[str],
        local_comment_counts: Dict[str, int],
    ) -> str:
        if not self._should_use_search_comment_db_strategy():
            return "full"
        if note_id not in existing_note_ids:
            return "full"
        if self._normalize_comment_count(local_comment_counts.get(note_id, 0)) <= 0:
            return "full"
        return "incremental"

    async def _dispatch_search_note_comments(
        self,
        note_details: List[Optional[Dict]],
        existing_note_ids: Set[str],
        local_comment_counts: Dict[str, int],
    ) -> None:
        valid_note_details = [note_detail for note_detail in note_details if note_detail]
        if not valid_note_details:
            return

        if not config.ENABLE_GET_COMMENTS:
            utils.logger.info("[XiaoHongShuCrawler._dispatch_search_note_comments] Crawling comment mode is not enabled")
            return

        full_note_ids: List[str] = []
        full_xsec_tokens: List[str] = []
        incremental_note_details: List[Dict] = []

        for note_detail in valid_note_details:
            note_id = str(note_detail.get("note_id", "") or "").strip()
            xsec_token = str(note_detail.get("xsec_token", "") or "").strip()
            if not note_id or not xsec_token:
                continue

            comment_strategy = self._resolve_search_comment_strategy(
                note_id,
                existing_note_ids,
                local_comment_counts,
            )
            if comment_strategy == "incremental":
                await self._seed_detail_state_from_db_comments(note_id)
                incremental_note_details.append(note_detail)
                continue

            full_note_ids.append(note_id)
            full_xsec_tokens.append(xsec_token)

        if full_note_ids:
            await self.batch_get_note_comments(full_note_ids, full_xsec_tokens)

        if incremental_note_details:
            semaphore = asyncio.Semaphore(config.MAX_CONCURRENCY_NUM)
            task_list: List[Task] = []
            for note_detail in incremental_note_details:
                note_id = str(note_detail.get("note_id", "") or "").strip()
                task = asyncio.create_task(
                    self._get_search_incremental_comments(note_detail, semaphore),
                    name=note_id,
                )
                task_list.append(task)

            results = await asyncio.gather(*task_list, return_exceptions=True)
            for task, result in zip(task_list, results):
                if isinstance(result, Exception):
                    utils.logger.error(
                        "[XiaoHongShuCrawler._dispatch_search_note_comments] "
                        f"Get incremental comments failed for note {task.get_name()}: {result}"
                    )

    async def _get_search_incremental_comments(
        self,
        note_detail: Dict,
        semaphore: asyncio.Semaphore,
    ) -> None:
        async with semaphore:
            note_id = str(note_detail.get("note_id", "") or "").strip()
            xsec_token = str(note_detail.get("xsec_token", "") or "").strip()
            if not note_id or not xsec_token:
                return
            await self.get_comments_incremental(
                note_id=note_id,
                xsec_token=xsec_token,
                note_detail=note_detail,
            )

    async def _count_existing_search_results(self, note_ids: List[str]) -> int:
        if not getattr(config, "ENABLE_XHS_SEARCH_SORT_AUTO_SWITCH", True):
            return 0
        if config.SAVE_DATA_OPTION not in SEARCH_SORT_DUPLICATE_CHECK_SAVE_OPTIONS:
            return 0

        normalized_note_ids = [
            note_id.strip()
            for note_id in note_ids
            if isinstance(note_id, str) and note_id.strip()
        ]
        if not normalized_note_ids:
            return 0

        async with get_session() as session:
            if session is None:
                return 0
            stmt = select(func.count(func.distinct(XhsNote.note_id))).where(
                XhsNote.note_id.in_(normalized_note_ids)
            )
            result = await session.execute(stmt)
            return int(result.scalar() or 0)

    async def get_creators_and_notes(self) -> None:
        """Get creator's notes and retrieve their comment information."""
        utils.logger.info("[XiaoHongShuCrawler.get_creators_and_notes] Begin get Xiaohongshu creators")
        for creator_url in config.XHS_CREATOR_ID_LIST:
            try:
                # Parse creator URL to get user_id and security tokens
                creator_info: CreatorUrlInfo = parse_creator_info_from_url(creator_url)
                utils.logger.info(f"[XiaoHongShuCrawler.get_creators_and_notes] Parse creator URL info: {creator_info}")
                user_id = creator_info.user_id

                # get creator detail info from web html content
                createor_info: Dict = await self.xhs_client.get_creator_info(
                    user_id=user_id,
                    xsec_token=creator_info.xsec_token,
                    xsec_source=creator_info.xsec_source
                )
                if createor_info:
                    await xhs_store.save_creator(user_id, creator=createor_info)
            except ValueError as e:
                utils.logger.error(f"[XiaoHongShuCrawler.get_creators_and_notes] Failed to parse creator URL: {e}")
                continue

            creator_session = self.custom_state.begin_creator_session(user_id)
            all_notes_list = await self.xhs_client.get_all_notes_by_creator(
                user_id=user_id,
                crawl_interval=utils.get_scene_delay_seconds("creator_enter"),
                xsec_token=creator_info.xsec_token,
                xsec_source=creator_info.xsec_source,
            )
            new_notes, existing_notes = creator_session.classify_contents(
                all_notes_list,
                lambda item: get_object_value(item, "note_id"),
                lambda item: get_object_value(item, "time", "last_update_time"),
            )
            if creator_session.state_hit:
                utils.logger.info(
                    f"[XiaoHongShuCrawler.get_creators_and_notes] State hit for creator {user_id}, skip old works: {creator_session.skipped_contents}"
                )
            await self.fetch_creator_notes_detail(new_notes, fetch_media=True)
            await self.fetch_creator_notes_detail(existing_notes, fetch_media=False)
            await self.custom_state.save_creator_session(creator_session)

    async def fetch_creator_notes_detail(self, note_list: List[Dict], fetch_media: bool = True):
        """并发获取作品详情，按需抓取媒体并执行评论增量。"""
        if not note_list:
            return
        semaphore = asyncio.Semaphore(config.MAX_CONCURRENCY_NUM)
        task_list = [
            self.get_note_detail_async_task(
                note_id=post_item.get("note_id"),
                xsec_source=post_item.get("xsec_source"),
                xsec_token=post_item.get("xsec_token"),
                semaphore=semaphore,
            ) for post_item in note_list
        ]

        note_details = await asyncio.gather(*task_list)
        for note_detail in note_details:
            if note_detail:
                await xhs_store.update_xhs_note(note_detail)
                self._track_comment_reconcile_target(note_detail)
                if fetch_media:
                    await self.get_notice_media(note_detail)
                await self.get_comments_incremental(
                    note_id=note_detail.get("note_id", ""),
                    xsec_token=note_detail.get("xsec_token", ""),
                    note_detail=note_detail,
                )

    async def get_specified_notes(self):
        """Get the information and comments of the specified post

        Note: Must specify note_id, xsec_source, xsec_token
        """
        get_note_detail_task_list = []
        detail_semaphore = asyncio.Semaphore(config.MAX_CONCURRENCY_NUM)
        for full_note_url in config.XHS_SPECIFIED_NOTE_URL_LIST:
            note_url_info: NoteUrlInfo = parse_note_info_from_note_url(full_note_url)
            utils.logger.info(f"[XiaoHongShuCrawler.get_specified_notes] Parse note url info: {note_url_info}")
            crawler_task = self.get_note_detail_async_task(
                note_id=note_url_info.note_id,
                xsec_source=note_url_info.xsec_source,
                xsec_token=note_url_info.xsec_token,
                semaphore=detail_semaphore,
            )
            get_note_detail_task_list.append(crawler_task)

        note_details = await asyncio.gather(*get_note_detail_task_list)
        for note_detail in note_details:
            if note_detail:
                await xhs_store.update_xhs_note(note_detail)
                await self.get_notice_media(note_detail)
                self._track_comment_reconcile_target(note_detail)
                if config.ENABLE_GET_COMMENTS:
                    await self._fetch_specified_note_comments(note_detail)

    async def _fetch_specified_note_comments(self, note_detail: Dict) -> None:
        note_id = note_detail.get("note_id", "")
        xsec_token = note_detail.get("xsec_token", "")
        if self._should_force_full_comments_for_specified_notes():
            await self.get_comments(
                note_id=note_id,
                xsec_token=xsec_token,
                semaphore=asyncio.Semaphore(config.MAX_CONCURRENCY_NUM),
            )
            return

        if self._should_use_initial_full_comments_for_specified_notes():
            detail_session = self.custom_state.begin_detail_session(note_id)
            if not detail_session.state_hit:
                await self._fetch_initial_full_comments_for_specified_note(note_detail, detail_session)
                return

        await self.get_comments_incremental(
            note_id=note_id,
            xsec_token=xsec_token,
            note_detail=note_detail,
        )

    async def _fetch_initial_full_comments_for_specified_note(
        self,
        note_detail: Dict,
        detail_session,
    ) -> None:
        note_id = note_detail.get("note_id", "")
        xsec_token = note_detail.get("xsec_token", "")
        detail_session.content_ts = normalize_timestamp(
            get_object_value(note_detail, "last_update_time", "time")
        ) or 0

        async def save_full_comments(current_note_id: str, comments: List[Dict]) -> None:
            await xhs_store.batch_update_xhs_note_comments(current_note_id, comments)
            detail_session.filter_comments(
                comments,
                lambda item: get_object_value(item, "id"),
                lambda item: get_object_value(item, "create_time"),
            )

        crawl_interval = utils.get_scene_delay_seconds("before_comments")
        await self.xhs_client.get_note_all_comments(
            note_id=note_id,
            xsec_token=xsec_token,
            crawl_interval=crawl_interval,
            callback=save_full_comments,
            max_count=self._get_comment_fetch_limit(),
        )
        await self.custom_state.save_detail_session(detail_session)
        await utils.sleep_for_scene(
            "before_comments",
            reason=f"xhs comments {note_id}",
        )

    @staticmethod
    def _should_use_initial_full_comments_for_specified_notes() -> bool:
        return bool(getattr(config, "XHS_SPECIFIED_NOTE_INITIAL_FULL_COMMENTS", False))

    @staticmethod
    def _should_force_full_comments_for_specified_notes() -> bool:
        return bool(getattr(config, "XHS_SPECIFIED_NOTE_FORCE_FULL_COMMENTS", False))

    async def get_note_detail_async_task(
        self,
        note_id: str,
        xsec_source: str,
        xsec_token: str,
        semaphore: asyncio.Semaphore,
    ) -> Optional[Dict]:
        """Get note detail

        Args:
            note_id:
            xsec_source:
            xsec_token:
            semaphore:

        Returns:
            Dict: note detail
        """
        note_detail = None
        utils.logger.info(f"[get_note_detail_async_task] Begin get note detail, note_id: {note_id}")
        async with semaphore:
            try:
                try:
                    note_detail = await self.xhs_client.get_note_by_id(note_id, xsec_source, xsec_token)
                except RetryError:
                    pass

                if not note_detail:
                    note_detail = await self.xhs_client.get_note_by_id_from_html(note_id, xsec_source, xsec_token,
                                                                                 enable_cookie=True)
                    if not note_detail:
                        raise Exception(f"[get_note_detail_async_task] Failed to get note detail, Id: {note_id}")

                note_detail.update({"xsec_token": xsec_token, "xsec_source": xsec_source})

                await utils.sleep_for_scene(
                    "detail_read",
                    reason=f"xhs note detail {note_id}",
                )

                return note_detail

            except NoteNotFoundError as ex:
                utils.logger.warning(f"[XiaoHongShuCrawler.get_note_detail_async_task] Note not found: {note_id}, {ex}")
                return None
            except DataFetchError as ex:
                utils.logger.error(f"[XiaoHongShuCrawler.get_note_detail_async_task] Get note detail error: {ex}")
                return None
            except KeyError as ex:
                utils.logger.error(f"[XiaoHongShuCrawler.get_note_detail_async_task] have not fund note detail note_id:{note_id}, err: {ex}")
                return None

    async def batch_get_note_comments(self, note_list: List[str], xsec_tokens: List[str]):
        """Batch get note comments"""
        if not config.ENABLE_GET_COMMENTS:
            utils.logger.info(f"[XiaoHongShuCrawler.batch_get_note_comments] Crawling comment mode is not enabled")
            return

        utils.logger.info(f"[XiaoHongShuCrawler.batch_get_note_comments] Begin batch get note comments, note list: {note_list}")
        semaphore = asyncio.Semaphore(config.MAX_CONCURRENCY_NUM)
        task_list: List[Task] = []
        for index, note_id in enumerate(note_list):
            task = asyncio.create_task(
                self.get_comments(note_id=note_id, xsec_token=xsec_tokens[index], semaphore=semaphore),
                name=note_id,
            )
            task_list.append(task)
        results = await asyncio.gather(*task_list, return_exceptions=True)
        for task, result in zip(task_list, results):
            if isinstance(result, Exception):
                utils.logger.error(
                    f"[XiaoHongShuCrawler.batch_get_note_comments] Get comments failed for note {task.get_name()}: {result}"
                )

    async def get_comments(self, note_id: str, xsec_token: str, semaphore: asyncio.Semaphore):
        """Get note comments with keyword filtering and quantity limitation"""
        async with semaphore:
            utils.logger.info(f"[XiaoHongShuCrawler.get_comments] Begin get note id comments {note_id}")
            crawl_interval = utils.get_scene_delay_seconds("before_comments")
            await self.xhs_client.get_note_all_comments(
                note_id=note_id,
                xsec_token=xsec_token,
                crawl_interval=crawl_interval,
                callback=xhs_store.batch_update_xhs_note_comments,
                max_count=self._get_comment_fetch_limit(),
            )

            await utils.sleep_for_scene(
                "before_comments",
                reason=f"xhs comments {note_id}",
            )

    async def get_comments_incremental(self, note_id: str, xsec_token: str, note_detail: Dict) -> None:
        comment_count = get_object_value(note_detail, "interact_info.comment_count")
        session = self.custom_state.begin_detail_session(note_id)
        session.content_ts = normalize_timestamp(
            get_object_value(note_detail, "last_update_time", "time")
        ) or 0
        if session.state_hit:
            utils.logger.info(f"[XiaoHongShuCrawler.get_comments_incremental] State hit for note {note_id}")
        if session.should_skip_comment_fetch(comment_count):
            utils.logger.info(f"[XiaoHongShuCrawler.get_comments_incremental] Skip comment fetch for note {note_id}")
            await self.custom_state.save_detail_session(session)
            return

        async def save_incremental_comments(current_note_id: str, comments: List[Dict]) -> None:
            new_comments = session.filter_comments(
                comments,
                lambda item: get_object_value(item, "id"),
                lambda item: get_object_value(item, "create_time"),
            )
            if new_comments:
                await xhs_store.batch_update_xhs_note_comments(current_note_id, new_comments)

        await self.xhs_client.get_note_all_comments(
            note_id=note_id,
            xsec_token=xsec_token,
            crawl_interval=utils.get_scene_delay_seconds("before_comments"),
            callback=save_incremental_comments,
            max_count=self._get_comment_fetch_limit(),
        )
        if session.skipped_comments:
            utils.logger.info(
                f"[XiaoHongShuCrawler.get_comments_incremental] Skip old comments for note {note_id}: {session.skipped_comments}"
            )
        await self.custom_state.save_detail_session(session)

    def _track_comment_reconcile_target(self, note_detail: Dict) -> None:
        note_id = str(note_detail.get("note_id", "") or "").strip()
        if not note_id:
            return

        target = self._comment_reconcile_targets.setdefault(note_id, {})
        xsec_token = str(note_detail.get("xsec_token", "") or "").strip()
        if xsec_token:
            target["xsec_token"] = xsec_token

        remote_comment_count = self._normalize_comment_count(
            get_object_value(note_detail, "interact_info.comment_count", "comment_count")
        )
        target["comment_count"] = max(
            self._normalize_comment_count(target.get("comment_count", 0)),
            remote_comment_count,
        )

    async def _load_local_comment_counts(self, note_ids: List[str]) -> Dict[str, int]:
        if not note_ids:
            return {}

        async with get_session() as session:
            if session is None:
                return {}

            stmt = (
                select(
                    XhsNoteComment.note_id.label("note_id"),
                    func.count(func.distinct(XhsNoteComment.comment_id)).label("local_comment_count"),
                )
                .where(XhsNoteComment.note_id.in_(note_ids))
                .group_by(XhsNoteComment.note_id)
            )
            result = await session.execute(stmt)
            local_count_rows = result.mappings().all()

        return {
            str(row.get("note_id", "") or ""): self._normalize_comment_count(
                row.get("local_comment_count", 0)
            )
            for row in local_count_rows
        }

    async def _seed_detail_state_from_db_comments(self, note_id: str) -> None:
        detail_session = self.custom_state.begin_detail_session(note_id)
        if detail_session.state_hit or not detail_session.enabled:
            return
        if not self._should_use_search_comment_db_strategy():
            return

        async with get_session() as session:
            if session is None:
                return

            stmt = (
                select(
                    XhsNoteComment.comment_id.label("comment_id"),
                    XhsNoteComment.create_time.label("create_time"),
                )
                .where(XhsNoteComment.note_id == note_id)
                .order_by(XhsNoteComment.create_time.desc(), XhsNoteComment.id.desc())
                .limit(self.custom_state.seen_ids_limit)
            )
            result = await session.execute(stmt)
            rows = result.mappings().all()

        if not rows:
            return

        detail_session = self.custom_state.begin_detail_session(note_id)
        if detail_session.state_hit or not detail_session.enabled:
            return

        comment_ids: List[str] = []
        last_comment_ts = 0
        for row in reversed(rows):
            comment_id = str(row.get("comment_id", "") or "").strip()
            if comment_id:
                comment_ids.append(comment_id)
            last_comment_ts = max(
                last_comment_ts,
                normalize_timestamp(row.get("create_time")) or 0,
            )

        if not comment_ids and last_comment_ts <= 0:
            return

        detail_session.recorded_comment_ids.extend(comment_ids)
        detail_session.recorded_comment_ts = last_comment_ts
        await self.custom_state.save_detail_session(detail_session)

    async def _load_recent_incomplete_comment_targets(self) -> Dict[str, Dict[str, object]]:
        if config.SAVE_DATA_OPTION not in COMMENT_RECONCILE_SAVE_OPTIONS:
            return {}

        scan_limit = max(
            60,
            self._normalize_comment_count(getattr(config, "CRAWLER_MAX_NOTES_COUNT", 0)) * 3,
        )
        async with get_session() as session:
            if session is None:
                return {}

            comment_counts_subquery = (
                select(
                    XhsNoteComment.note_id.label("note_id"),
                    func.count(func.distinct(XhsNoteComment.comment_id)).label("local_comment_count"),
                )
                .group_by(XhsNoteComment.note_id)
                .subquery()
            )
            stmt = (
                select(
                    XhsNote.note_id.label("note_id"),
                    XhsNote.xsec_token.label("xsec_token"),
                    XhsNote.comment_count.label("comment_count"),
                    func.coalesce(comment_counts_subquery.c.local_comment_count, 0).label("local_comment_count"),
                )
                .outerjoin(comment_counts_subquery, comment_counts_subquery.c.note_id == XhsNote.note_id)
                .order_by(XhsNote.last_modify_ts.desc())
                .limit(scan_limit)
            )
            result = await session.execute(stmt)
            rows = result.mappings().all()

        incomplete_targets: Dict[str, Dict[str, object]] = {}
        for row in rows:
            note_id = str(row.get("note_id", "") or "").strip()
            xsec_token = str(row.get("xsec_token", "") or "").strip()
            remote_comment_count = self._normalize_comment_count(row.get("comment_count", 0))
            local_comment_count = self._normalize_comment_count(row.get("local_comment_count", 0))
            if not note_id or not xsec_token:
                continue
            if remote_comment_count <= 0 or local_comment_count >= remote_comment_count:
                continue
            incomplete_targets[note_id] = {
                "xsec_token": xsec_token,
                "comment_count": remote_comment_count,
            }

        return incomplete_targets

    async def reconcile_tracked_note_comments(self) -> None:
        if not config.ENABLE_GET_COMMENTS:
            return
        if config.SAVE_DATA_OPTION not in COMMENT_RECONCILE_SAVE_OPTIONS:
            return
        reconcile_targets = dict(self._comment_reconcile_targets)
        recent_incomplete_targets = await self._load_recent_incomplete_comment_targets()
        for note_id, target in recent_incomplete_targets.items():
            existing_target = reconcile_targets.setdefault(note_id, {})
            if not existing_target.get("xsec_token") and target.get("xsec_token"):
                existing_target["xsec_token"] = target["xsec_token"]
            existing_target["comment_count"] = max(
                self._normalize_comment_count(existing_target.get("comment_count", 0)),
                self._normalize_comment_count(target.get("comment_count", 0)),
            )

        if not reconcile_targets:
            return

        tracked_note_ids = list(reconcile_targets.keys())
        local_comment_counts = await self._load_local_comment_counts(tracked_note_ids)
        max_rounds = max(
            1,
            self._normalize_comment_count(
                getattr(config, "XHS_COMMENT_RECONCILE_MAX_ROUNDS", 3)
            ),
        )

        for current_round in range(1, max_rounds + 1):
            incomplete_note_ids: List[str] = []
            incomplete_xsec_tokens: List[str] = []
            round_before_counts: Dict[str, int] = {}
            for note_id, target in reconcile_targets.items():
                xsec_token = str(target.get("xsec_token", "") or "").strip()
                remote_comment_count = self._normalize_comment_count(target.get("comment_count", 0))
                if not xsec_token or remote_comment_count <= 0:
                    continue

                local_comment_count = local_comment_counts.get(note_id, 0)
                if local_comment_count >= remote_comment_count:
                    continue

                incomplete_note_ids.append(note_id)
                incomplete_xsec_tokens.append(xsec_token)
                round_before_counts[note_id] = local_comment_count

            if not incomplete_note_ids:
                return

            utils.logger.info(
                "[XiaoHongShuCrawler.reconcile_tracked_note_comments] "
                f"Round {current_round}/{max_rounds}, retry incomplete comments for {len(incomplete_note_ids)} notes"
            )
            await self.batch_get_note_comments(incomplete_note_ids, incomplete_xsec_tokens)

            refreshed_counts = await self._load_local_comment_counts(incomplete_note_ids)
            local_comment_counts.update(refreshed_counts)
            has_progress = any(
                local_comment_counts.get(note_id, 0) > round_before_counts.get(note_id, 0)
                for note_id in incomplete_note_ids
            )
            if not has_progress:
                utils.logger.warning(
                    "[XiaoHongShuCrawler.reconcile_tracked_note_comments] "
                    "No progress after retry round, stop reconciling to avoid endless loop"
                )
                return

    @staticmethod
    def _normalize_comment_count(value: object) -> int:
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    def _get_comment_fetch_limit(self) -> int:
        configured_value = getattr(
            config,
            "XHS_MAX_COMMENTS_COUNT_SINGLENOTES",
            config.CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES,
        )
        try:
            return int(configured_value)
        except (TypeError, ValueError):
            return int(config.CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES)

    async def create_xhs_client(self, httpx_proxy: Optional[str]) -> XiaoHongShuClient:
        """Create Xiaohongshu client"""
        utils.logger.info("[XiaoHongShuCrawler.create_xhs_client] Begin create Xiaohongshu API client ...")
        cookie_str, cookie_dict = utils.convert_cookies(await self.browser_context.cookies())
        xhs_client_obj = XiaoHongShuClient(
            proxy=httpx_proxy,
            headers={
                "accept": "application/json, text/plain, */*",
                "accept-language": "zh-CN,zh;q=0.9",
                "cache-control": "no-cache",
                "content-type": "application/json;charset=UTF-8",
                "origin": "https://www.xiaohongshu.com",
                "pragma": "no-cache",
                "priority": "u=1, i",
                "referer": "https://www.xiaohongshu.com/",
                "sec-ch-ua": '"Chromium";v="136", "Google Chrome";v="136", "Not.A/Brand";v="99"',
                "sec-ch-ua-mobile": "?0",
                "sec-ch-ua-platform": '"Windows"',
                "sec-fetch-dest": "empty",
                "sec-fetch-mode": "cors",
                "sec-fetch-site": "same-site",
                "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36",
                "Cookie": cookie_str,
            },
            playwright_page=self.context_page,
            cookie_dict=cookie_dict,
            proxy_ip_pool=self.ip_proxy_pool,  # Pass proxy pool for automatic refresh
        )
        return xhs_client_obj

    async def open_entry_page(self, page: Page) -> None:
        """打开小红书首页并完成轻量预热。"""
        try:
            await page.goto(self.index_url, wait_until="domcontentloaded")
        except PlaywrightTimeoutError:
            # 首页偶发长时间 pending 时退化到更宽松的等待条件，避免直接中断整批回补。
            utils.logger.warning(
                "[XiaoHongShuCrawler.open_entry_page] "
                "Navigate homepage timed out with domcontentloaded, retry with commit"
            )
            await page.goto(self.index_url, wait_until="commit")
        await utils.warm_up_page(page, scene="entry_warmup")

    async def launch_browser(
        self,
        chromium: BrowserType,
        playwright_proxy: Optional[Dict],
        user_agent: Optional[str],
        headless: bool = True,
    ) -> BrowserContext:
        """Launch browser and create browser context"""
        utils.logger.info("[XiaoHongShuCrawler.launch_browser] Begin create browser context ...")
        launch_options = self._get_standard_browser_launch_options()
        if config.SAVE_LOGIN_STATE:
            # feat issue #14
            # we will save login state to avoid login every time
            user_data_dir = os.path.join(os.getcwd(), "browser_data", config.USER_DATA_DIR % config.PLATFORM)  # type: ignore
            browser_context = await chromium.launch_persistent_context(
                user_data_dir=user_data_dir,
                accept_downloads=True,
                headless=headless,
                proxy=playwright_proxy,  # type: ignore
                viewport={
                    "width": 1920,
                    "height": 1080
                },
                user_agent=user_agent,
                **launch_options,
            )
            return browser_context
        else:
            browser = await chromium.launch(
                headless=headless,
                proxy=playwright_proxy,
                **launch_options,
            )  # type: ignore
            browser_context = await browser.new_context(viewport={"width": 1920, "height": 1080}, user_agent=user_agent)
            return browser_context

    def _get_standard_browser_launch_options(self) -> Dict[str, str]:
        if config.CUSTOM_BROWSER_PATH and os.path.isfile(config.CUSTOM_BROWSER_PATH):
            utils.logger.info(
                f"[XiaoHongShuCrawler.launch_browser] Use custom browser executable: {config.CUSTOM_BROWSER_PATH}"
            )
            return {"executable_path": config.CUSTOM_BROWSER_PATH}

        browser_paths = BrowserLauncher().detect_browser_paths()
        if browser_paths:
            utils.logger.info(
                f"[XiaoHongShuCrawler.launch_browser] Use system browser executable: {browser_paths[0]}"
            )
            return {"executable_path": browser_paths[0]}

        utils.logger.warning(
            "[XiaoHongShuCrawler.launch_browser] No system browser executable detected, fallback to Playwright default browser"
        )
        return {}

    async def launch_browser_with_cdp(
        self,
        playwright: Playwright,
        playwright_proxy: Optional[Dict],
        user_agent: Optional[str],
        headless: bool = True,
    ) -> BrowserContext:
        """Launch browser using CDP mode"""
        try:
            self.cdp_manager = CDPBrowserManager()
            browser_context = await self.cdp_manager.launch_and_connect(
                playwright=playwright,
                playwright_proxy=playwright_proxy,
                user_agent=user_agent,
                headless=headless,
            )

            # Display browser information
            browser_info = await self.cdp_manager.get_browser_info()
            utils.logger.info(f"[XiaoHongShuCrawler] CDP browser info: {browser_info}")

            return browser_context

        except Exception as e:
            utils.logger.error(f"[XiaoHongShuCrawler] CDP mode launch failed, falling back to standard mode: {e}")
            # Fall back to standard mode
            chromium = playwright.chromium
            return await self.launch_browser(chromium, playwright_proxy, user_agent, headless)

    async def close(self):
        """Close browser context"""
        # Special handling if using CDP mode
        if self.cdp_manager:
            await self.cdp_manager.cleanup()
            self.cdp_manager = None
        else:
            await self.browser_context.close()
        utils.logger.info("[XiaoHongShuCrawler.close] Browser context closed ...")

    async def get_notice_media(self, note_detail: Dict):
        if not config.ENABLE_GET_MEIDAS:
            utils.logger.info(f"[XiaoHongShuCrawler.get_notice_media] Crawling image mode is not enabled")
            return
        await self.get_note_images(note_detail)
        await self.get_notice_video(note_detail)

    async def get_note_images(self, note_item: Dict):
        """Get note images. Please use get_notice_media

        Args:
            note_item: Note item dictionary
        """
        if not config.ENABLE_GET_MEIDAS:
            return
        note_id = note_item.get("note_id")
        image_list: List[Dict] = note_item.get("image_list", [])

        for img in image_list:
            if img.get("url_default") != "":
                img.update({"url": img.get("url_default")})

        if not image_list:
            return
        picNum = 0
        for pic in image_list:
            url = pic.get("url")
            if not url:
                continue
            content = await self.xhs_client.get_note_media(url)
            await asyncio.sleep(random.random())
            if content is None:
                continue
            extension_file_name = f"{picNum}.jpg"
            picNum += 1
            await xhs_store.update_xhs_note_image(note_id, content, extension_file_name)

    async def get_notice_video(self, note_item: Dict):
        """Get note videos. Please use get_notice_media

        Args:
            note_item: Note item dictionary
        """
        if not config.ENABLE_GET_MEIDAS:
            return
        note_id = note_item.get("note_id")

        videos = xhs_store.get_video_url_arr(note_item)

        if not videos:
            return
        videoNum = 0
        for url in videos:
            content = await self.xhs_client.get_note_media(url)
            await asyncio.sleep(random.random())
            if content is None:
                continue
            extension_file_name = f"{videoNum}.mp4"
            videoNum += 1
            await xhs_store.update_xhs_note_video(note_id, content, extension_file_name)
