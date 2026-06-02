# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/api/schemas/crawler.py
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

from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, field_validator


def normalize_keywords(value: str | None) -> str:
    """规范化搜索关键词，兼容多行与中英文逗号输入。"""
    if value is None:
        return ""

    normalized_text = (
        str(value)
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("，", ",")
        .replace("\n", ",")
    )
    keywords = [keyword.strip() for keyword in normalized_text.split(",") if keyword.strip()]
    return ",".join(keywords)


class PlatformEnum(str, Enum):
    """Supported media platforms"""
    XHS = "xhs"
    DOUYIN = "dy"
    KUAISHOU = "ks"
    BILIBILI = "bili"
    WEIBO = "wb"
    TIEBA = "tieba"
    ZHIHU = "zhihu"


class LoginTypeEnum(str, Enum):
    """Login method"""
    QRCODE = "qrcode"
    PHONE = "phone"
    COOKIE = "cookie"


class CrawlerTypeEnum(str, Enum):
    """Crawler type"""
    SEARCH = "search"
    DETAIL = "detail"
    CREATOR = "creator"


class SaveDataOptionEnum(str, Enum):
    """Data save option"""
    CSV = "csv"
    DB = "db"
    JSON = "json"
    JSONL = "jsonl"
    SQLITE = "sqlite"
    MONGODB = "mongodb"
    EXCEL = "excel"
    POSTGRES = "postgres"


class HumanizedStrategyEnum(str, Enum):
    """Humanized crawl rhythm strategy"""
    BALANCED = "balanced"
    FAST = "fast"
    CAUTIOUS = "cautious"


class CrawlerStartRequest(BaseModel):
    """Crawler start request"""
    platform: PlatformEnum
    login_type: LoginTypeEnum = LoginTypeEnum.QRCODE
    crawler_type: CrawlerTypeEnum = CrawlerTypeEnum.SEARCH
    keywords: str = ""  # Keywords for search mode
    specified_ids: str = ""  # Post/video ID list for detail mode, comma-separated
    creator_ids: str = ""  # Creator ID list for creator mode, comma-separated
    start_page: int = 1
    enable_comments: bool = True
    enable_sub_comments: bool = True
    save_option: SaveDataOptionEnum = SaveDataOptionEnum.SQLITE
    cookies: str = ""
    headless: bool = False
    enable_humanized_behavior: bool = True
    humanized_strategy: HumanizedStrategyEnum = HumanizedStrategyEnum.BALANCED

    @field_validator("keywords", mode="before")
    @classmethod
    def _normalize_keywords(cls, value: str | None) -> str:
        return normalize_keywords(value)


class CrawlerStatusResponse(BaseModel):
    """Crawler status response"""
    status: Literal["idle", "running", "stopping", "error"]
    platform: Optional[str] = None
    crawler_type: Optional[str] = None
    started_at: Optional[str] = None
    error_message: Optional[str] = None
    login_required: bool = False
    login_state: Optional[Literal["idle", "pending", "completed", "failed"]] = None
    login_message: Optional[str] = None
    login_qr_code_version: int = 0


class CrawlerQrCodeResponse(BaseModel):
    """Crawler QR code response"""
    version: int = 0
    qr_code: Optional[str] = None


class LogEntry(BaseModel):
    """Log entry"""
    id: int
    timestamp: str
    level: Literal["info", "warning", "error", "success", "debug"]
    message: str


class DataFileInfo(BaseModel):
    """Data file information"""
    name: str
    path: str
    size: int
    modified_at: str
    record_count: Optional[int] = None
