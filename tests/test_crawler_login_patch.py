# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tests/test_crawler_login_patch.py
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

import importlib
from datetime import datetime
from pathlib import Path

import pytest

from api.services.crawler_manager import CrawlerManager
from api.schemas.crawler import (
    CrawlerStartRequest,
    CrawlerTypeEnum,
    LoginTypeEnum,
    PlatformEnum,
    SaveDataOptionEnum,
)
import media_platform.xhs.login as xhs_login_module
from media_platform.xhs.login import LoginFailedError, XiaoHongShuLogin


crawler_manager_module = importlib.import_module("api.services.crawler_manager")


class _SequencedStdout:
    def __init__(self, lines: list[str] | None = None, remaining: str = "") -> None:
        self._lines = list(lines or [])
        self._remaining = remaining

    def readline(self) -> str:
        if self._lines:
            return self._lines.pop(0)
        return ""

    def read(self) -> str:
        remaining = self._remaining
        self._remaining = ""
        return remaining


class _FailingProcess:
    def __init__(self, lines: list[str], returncode: int = 1) -> None:
        self.stdout = _SequencedStdout(lines=lines)
        self.returncode = returncode
        self._first_poll = True

    def poll(self):
        if self._first_poll:
            self._first_poll = False
            return None
        return self.returncode


def _build_running_manager() -> CrawlerManager:
    manager = CrawlerManager()
    manager.status = "running"
    manager.started_at = datetime(2025, 1, 1)
    manager.current_config = CrawlerStartRequest(
        platform=PlatformEnum.XHS,
        login_type=LoginTypeEnum.QRCODE,
        crawler_type=CrawlerTypeEnum.SEARCH,
        save_option=SaveDataOptionEnum.JSONL,
        keywords="test",
    )
    return manager


class _FakeClickable:
    def __init__(self) -> None:
        self.clicked = False

    async def click(self) -> None:
        self.clicked = True


class _FakePageForLogin:
    def __init__(self) -> None:
        self.login_button = _FakeClickable()

    def locator(self, _selector: str) -> _FakeClickable:
        return self.login_button


class _FakeBrowserContext:
    async def cookies(self) -> list[dict[str, str]]:
        return []


class _FakeCacheClient:
    def get(self, _key: str):
        return None


@pytest.mark.asyncio
async def test_login_failure_state_is_preserved_after_process_exit() -> None:
    manager = _build_running_manager()
    manager.process = _FailingProcess(
        ["[XiaoHongShuLogin.login_by_qrcode] Login xiaohongshu failed by qrcode login method ...\n"]
    )
    started: list[str] = []

    async def _fake_start_backfill_if_idle() -> bool:
        started.append("backfill")
        return True

    manager.start_backfill_if_idle = _fake_start_backfill_if_idle

    await manager._read_output()

    status_payload = manager.get_status()
    assert status_payload["status"] == "idle"
    assert status_payload["login_state"] == "failed"
    assert "扫码登录失败" in (status_payload["login_message"] or "")
    assert started == ["backfill"]


@pytest.mark.asyncio
async def test_login_failure_zero_exit_is_not_reported_as_success() -> None:
    manager = _build_running_manager()
    manager.process = _FailingProcess(
        ["[XiaoHongShuLogin.login_by_qrcode] Login xiaohongshu failed by qrcode login method ...\n"],
        returncode=0,
    )
    started: list[str] = []

    async def _fake_start_backfill_if_idle() -> bool:
        started.append("backfill")
        return True

    manager.start_backfill_if_idle = _fake_start_backfill_if_idle

    await manager._read_output()

    assert any(log.level == "warning" for log in manager.logs)
    assert any("login failure" in log.message.lower() for log in manager.logs)
    assert started == ["backfill"]


@pytest.mark.asyncio
async def test_completed_login_state_is_cleared_after_process_error_exit() -> None:
    manager = _build_running_manager()
    manager.process = _FailingProcess(
        ["[XiaoHongShuLogin.check_login_state] Login status confirmed by UI element ('Me' button).\n"],
        returncode=1,
    )
    started: list[str] = []

    async def _fake_start_backfill_if_idle() -> bool:
        started.append("backfill")
        return True

    manager.start_backfill_if_idle = _fake_start_backfill_if_idle

    await manager._read_output()

    status_payload = manager.get_status()
    assert status_payload["status"] == "idle"
    assert status_payload["login_state"] == "idle"
    assert status_payload["login_message"] is None
    assert any(log.message == "Crawler exited with code: 1" for log in manager.logs)
    assert started == ["backfill"]


@pytest.mark.asyncio
async def test_qrcode_login_raises_explicit_error_when_qrcode_not_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _fake_find_login_qrcode(*_args, **_kwargs) -> str:
        return ""

    async def _fast_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(xhs_login_module.utils, "find_login_qrcode", _fake_find_login_qrcode)
    monkeypatch.setattr(xhs_login_module.asyncio, "sleep", _fast_sleep)

    login = XiaoHongShuLogin(
        login_type="qrcode",
        browser_context=_FakeBrowserContext(),
        context_page=_FakePageForLogin(),
    )

    with pytest.raises(LoginFailedError, match="二维码"):
        await login.login_by_qrcode()


def test_login_failed_error_updates_detailed_login_message() -> None:
    manager = CrawlerManager()

    manager._handle_process_line(
        "LoginFailedError: 二维码登录失败：等待扫码确认超时或登录状态未建立。"
    )

    status_payload = manager.get_status()
    assert status_payload["login_state"] == "failed"
    assert status_payload["login_message"] == "二维码登录失败：等待扫码确认超时或登录状态未建立。"
    assert manager._parse_log_level(
        "LoginFailedError: 二维码登录失败：等待扫码确认超时或登录状态未建立。"
    ) == "error"


def test_qrcode_status_exposes_version_without_embedding_payload() -> None:
    manager = CrawlerManager()

    manager._handle_process_line("MEDIACRAWLER_QRCODE::abc123")

    status_payload = manager.get_status()
    assert status_payload["login_qr_code_version"] == 1
    assert "login_qr_code" not in status_payload

    qr_payload = manager.get_qrcode_payload()
    assert qr_payload == {"version": 1, "qr_code": "abc123"}


def test_intermediate_qrcode_miss_does_not_mark_login_failed() -> None:
    manager = CrawlerManager()

    manager._handle_process_line(
        "[XiaoHongShuLogin.login_by_qrcode] login failed , have not found qrcode please check ...."
    )

    status_payload = manager.get_status()
    assert status_payload["login_state"] != "failed"
    assert status_payload["login_message"] is None


@pytest.mark.asyncio
async def test_mobile_login_fails_fast_when_sms_code_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _fast_sleep(_seconds: float) -> None:
        return None

    class _FakeInput:
        async def fill(self, value: str) -> None:
            return None

    class _FakeLoginContainer:
        async def query_selector(self, selector: str):
            if selector in {"label.phone > input", "label.auth-code > input"}:
                return _FakeInput()
            return _FakeClickable()

    class _FakeMobilePage(_FakePageForLogin):
        async def wait_for_selector(self, selector: str, timeout: int | None = None):
            if selector == "div.login-container":
                return _FakeLoginContainer()
            return _FakeClickable()

    monkeypatch.setattr(xhs_login_module.asyncio, "sleep", _fast_sleep)
    monkeypatch.setattr(xhs_login_module.CacheFactory, "create_cache", lambda *_args, **_kwargs: _FakeCacheClient())

    login = XiaoHongShuLogin(
        login_type="phone",
        browser_context=_FakeBrowserContext(),
        context_page=_FakeMobilePage(),
        login_phone="13800138000",
    )

    with pytest.raises(LoginFailedError, match="验证码"):
        await login.login_by_mobile()


@pytest.mark.asyncio
async def test_start_failure_clears_stale_login_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = CrawlerManager()
    manager.login_state = "failed"
    manager.login_required = False
    manager.login_message = "stale error"

    def _raise_popen(*_args, **_kwargs):
        raise FileNotFoundError("uv not found")

    monkeypatch.setattr(crawler_manager_module.subprocess, "Popen", _raise_popen)

    request = CrawlerStartRequest(
        platform=PlatformEnum.XHS,
        login_type=LoginTypeEnum.QRCODE,
        crawler_type=CrawlerTypeEnum.SEARCH,
        save_option=SaveDataOptionEnum.SQLITE,
        keywords="test",
    )

    started = await manager.start(request)

    status_payload = manager.get_status()
    assert started is False
    assert status_payload["login_state"] == "idle"
    assert status_payload["login_message"] is None


def test_media_crawle_page_uses_dismiss_state_and_separate_qrcode_fetch() -> None:
    page_path = Path(__file__).resolve().parents[1] / "api" / "webui" / "MediaCrawle.html"
    html_content = page_path.read_text(encoding="utf-8")

    assert "dismissedStateKey" in html_content
    assert "/api/crawler/qrcode" in html_content
    assert "login_qr_code_version" in html_content
    assert "status.status" in html_content
