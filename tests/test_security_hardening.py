# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tests/test_security_hardening.py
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
import inspect
import runpy
import sys
import tempfile
import types
import asyncio
from datetime import datetime
from types import SimpleNamespace

import pytest
import uvicorn
from fastapi import HTTPException

import config
from database import db as database_module
from database import db_session as db_session_module
from api.routers.crawler import start_crawler
from api.schemas.crawler import (
    CrawlerStartRequest,
    CrawlerTypeEnum,
    HumanizedStrategyEnum,
    LoginTypeEnum,
    PlatformEnum,
    SaveDataOptionEnum,
)
from api.services.crawler_manager import CrawlerManager
from cmd_arg.arg import parse_cmd
from media_platform.tieba.core import TieBaCrawler

crawler_manager_module = importlib.import_module("api.services.crawler_manager")


class _DummyTask:
    def cancel(self) -> None:
        return None


class _FakeStdout:
    def __init__(self) -> None:
        self.closed = False

    def readline(self) -> str:
        return ""

    def read(self) -> str:
        return ""

    def close(self) -> None:
        self.closed = True


class _SequencedStdout(_FakeStdout):
    def __init__(self, lines: list[str] | None = None, remaining: str = "") -> None:
        super().__init__()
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


class _FakeExitedProcess:
    returncode = 0
    stdout = _FakeStdout()

    def poll(self) -> int:
        return 0


@pytest.mark.asyncio
async def test_start_redacts_cookie_in_log_but_keeps_runtime_argument(monkeypatch: pytest.MonkeyPatch) -> None:
    manager = CrawlerManager()
    captured: dict[str, object] = {}

    class _FakePopen:
        def __init__(self, args, **kwargs) -> None:
            captured["args"] = args
            captured["kwargs"] = kwargs

        def poll(self) -> None:
            return None

    def _fake_create_task(coro):
        coro.close()
        return _DummyTask()

    monkeypatch.setattr(crawler_manager_module.subprocess, "Popen", _FakePopen)
    monkeypatch.setattr(crawler_manager_module.asyncio, "create_task", _fake_create_task)

    cookies = "session=top-secret-cookie"
    request = CrawlerStartRequest(
        platform=PlatformEnum.XHS,
        login_type=LoginTypeEnum.COOKIE,
        crawler_type=CrawlerTypeEnum.SEARCH,
        save_option=SaveDataOptionEnum.JSONL,
        cookies=cookies,
        keywords="test",
    )

    started = await manager.start(request)

    assert started is True
    assert cookies in captured["args"]
    assert cookies not in manager.logs[0].message
    assert "<redacted>" in manager.logs[0].message


@pytest.mark.asyncio
async def test_save_options_and_schema_include_postgres() -> None:
    api_main = importlib.import_module("api.main")

    assert SaveDataOptionEnum.POSTGRES.value == "postgres"
    assert HumanizedStrategyEnum.BALANCED.value == "balanced"

    options = await api_main.get_config_options()
    save_options = [item["value"] for item in options["save_options"]]
    login_types = [item["value"] for item in options["login_types"]]
    humanized_strategies = [item["value"] for item in options["humanized_strategies"]]

    assert "postgres" in save_options
    assert "phone" in login_types
    assert "balanced" in humanized_strategies
    assert options["runtime_defaults"]["enable_humanized_behavior"] is True


@pytest.mark.asyncio
async def test_media_crawle_config_labels_are_all_chinese() -> None:
    api_main = importlib.import_module("api.main")

    platforms = await api_main.get_platforms()
    options = await api_main.get_config_options()

    assert platforms["platforms"][0]["label"] == "小红书"
    assert options["login_types"] == [
        {"value": "qrcode", "label": "二维码登录"},
        {"value": "phone", "label": "手机号登录"},
        {"value": "cookie", "label": "Cookie 登录"},
    ]
    assert options["crawler_types"] == [
        {"value": "search", "label": "搜索模式"},
        {"value": "detail", "label": "详情模式"},
        {"value": "creator", "label": "创作者模式"},
    ]
    assert options["humanized_strategies"] == [
        {"value": "balanced", "label": "均衡"},
        {"value": "fast", "label": "快速"},
        {"value": "cautious", "label": "谨慎"},
    ]


def test_api_main_script_binds_webui_to_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    def _fake_run(app, host: str, port: int) -> None:
        captured["app"] = app
        captured["host"] = host
        captured["port"] = port

    monkeypatch.setattr(uvicorn, "run", _fake_run)
    sys.modules.pop("api.main", None)

    runpy.run_module("api.main", run_name="__main__")

    assert captured["host"] == "127.0.0.1"
    assert captured["port"] == 8080


def test_browser_launcher_binds_cdp_to_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_utils = types.ModuleType("tools.utils")
    fake_utils.logger = types.SimpleNamespace(
        info=lambda *args, **kwargs: None,
        error=lambda *args, **kwargs: None,
        warning=lambda *args, **kwargs: None,
    )

    monkeypatch.setitem(sys.modules, "tools.utils", fake_utils)
    sys.modules.pop("tools.browser_launcher", None)

    browser_launcher = importlib.import_module("tools.browser_launcher")

    captured: dict[str, object] = {}

    class _FakePopen:
        def __init__(self, args, **kwargs) -> None:
            captured["args"] = args
            captured["kwargs"] = kwargs

        def poll(self) -> None:
            return None

    monkeypatch.setattr(browser_launcher.subprocess, "Popen", _FakePopen)

    launcher = browser_launcher.BrowserLauncher()
    launcher.system = "Darwin"
    launcher.launch_browser("/Applications/Fake.app/Contents/MacOS/Fake", 9222)

    assert "--remote-debugging-address=127.0.0.1" in captured["args"]


def test_browser_launcher_reports_early_exit_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    captured_errors: list[str] = []
    sys.modules.pop("tools.browser_launcher", None)

    browser_launcher = importlib.import_module("tools.browser_launcher")
    monkeypatch.setattr(
        browser_launcher.utils,
        "logger",
        types.SimpleNamespace(
            info=lambda *args, **kwargs: None,
            error=lambda message, *args, **kwargs: captured_errors.append(str(message)),
            warning=lambda *args, **kwargs: None,
        ),
    )

    class _ExitedProcess:
        returncode = 23

        def poll(self) -> int:
            return self.returncode

    launcher = browser_launcher.BrowserLauncher()
    launcher.browser_process = _ExitedProcess()
    launcher._browser_log_file = tempfile.TemporaryFile(mode="w+b")
    launcher._browser_log_file.write(b"Crashpad exploded")
    launcher._browser_log_file.flush()

    ready = launcher.wait_for_browser_ready(9222, timeout=1)

    assert ready is False
    diagnostic = launcher.get_startup_diagnostic()
    assert diagnostic is not None
    assert "exit code: 23" in diagnostic
    assert "Crashpad exploded" in diagnostic
    assert any("Crashpad exploded" in message for message in captured_errors)


@pytest.mark.asyncio
async def test_detail_mode_requires_specified_ids() -> None:
    request = CrawlerStartRequest(
        platform=PlatformEnum.XHS,
        login_type=LoginTypeEnum.QRCODE,
        crawler_type=CrawlerTypeEnum.DETAIL,
        save_option=SaveDataOptionEnum.JSONL,
        specified_ids="",
    )

    with pytest.raises(HTTPException) as exc_info:
        await start_crawler(request)

    assert exc_info.value.status_code == 400
    assert "specified_ids" in exc_info.value.detail


@pytest.mark.asyncio
async def test_creator_mode_requires_creator_ids() -> None:
    request = CrawlerStartRequest(
        platform=PlatformEnum.XHS,
        login_type=LoginTypeEnum.QRCODE,
        crawler_type=CrawlerTypeEnum.CREATOR,
        save_option=SaveDataOptionEnum.JSONL,
        creator_ids="",
    )

    with pytest.raises(HTTPException) as exc_info:
        await start_crawler(request)

    assert exc_info.value.status_code == 400
    assert "creator_ids" in exc_info.value.detail


@pytest.mark.asyncio
async def test_search_mode_requires_keywords() -> None:
    request = CrawlerStartRequest(
        platform=PlatformEnum.XHS,
        login_type=LoginTypeEnum.QRCODE,
        crawler_type=CrawlerTypeEnum.SEARCH,
        save_option=SaveDataOptionEnum.JSONL,
        keywords=" \n ， \n ",
    )

    with pytest.raises(HTTPException) as exc_info:
        await start_crawler(request)

    assert exc_info.value.status_code == 400
    assert "keywords" in exc_info.value.detail


def test_crawler_start_request_normalizes_multiline_keywords() -> None:
    request = CrawlerStartRequest(
        platform=PlatformEnum.XHS,
        login_type=LoginTypeEnum.QRCODE,
        crawler_type=CrawlerTypeEnum.SEARCH,
        save_option=SaveDataOptionEnum.JSONL,
        keywords=" Python \nAI\r\n数据分析，，\n\n机器学习, 深度学习 ",
    )

    assert request.keywords == "Python,AI,数据分析,机器学习,深度学习"


@pytest.mark.asyncio
async def test_parse_cmd_clears_platform_specific_ids_when_empty_option_is_explicit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "XHS_SPECIFIED_NOTE_URL_LIST", ["default-note"])

    await parse_cmd(
        [
            "--platform",
            "xhs",
            "--type",
            "detail",
            "--specified_id",
            "",
        ]
    )

    assert config.XHS_SPECIFIED_NOTE_URL_LIST == []


@pytest.mark.asyncio
async def test_parse_cmd_overrides_zhihu_specified_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "ZHIHU_SPECIFIED_ID_LIST", ["default-zhihu-note"])

    await parse_cmd(
        [
            "--platform",
            "zhihu",
            "--type",
            "detail",
            "--specified_id",
            "https://www.zhihu.com/question/1/answer/2,https://zhuanlan.zhihu.com/p/3",
        ]
    )

    assert config.ZHIHU_SPECIFIED_ID_LIST == [
        "https://www.zhihu.com/question/1/answer/2",
        "https://zhuanlan.zhihu.com/p/3",
    ]


@pytest.mark.asyncio
async def test_parse_cmd_overrides_tieba_creator_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "TIEBA_CREATOR_URL_LIST", ["default-tieba-creator"])

    await parse_cmd(
        [
            "--platform",
            "tieba",
            "--type",
            "creator",
            "--creator_id",
            "https://tieba.baidu.com/home/main/?id=test-user",
        ]
    )

    assert config.TIEBA_CREATOR_URL_LIST == [
        "https://tieba.baidu.com/home/main/?id=test-user"
    ]


def test_crawler_manager_build_command_includes_humanized_behavior_options() -> None:
    manager = CrawlerManager()
    request = CrawlerStartRequest(
        platform=PlatformEnum.XHS,
        login_type=LoginTypeEnum.QRCODE,
        crawler_type=CrawlerTypeEnum.SEARCH,
        save_option=SaveDataOptionEnum.JSONL,
        keywords="test",
        enable_humanized_behavior=False,
        humanized_strategy=HumanizedStrategyEnum.CAUTIOUS,
    )

    cmd = manager._build_command(request)

    assert "--enable_humanized_behavior" in cmd
    assert "false" in cmd
    assert "--humanized_strategy" in cmd
    assert "cautious" in cmd


def test_crawler_manager_build_command_uses_normalized_keywords() -> None:
    manager = CrawlerManager()
    request = CrawlerStartRequest(
        platform=PlatformEnum.XHS,
        login_type=LoginTypeEnum.QRCODE,
        crawler_type=CrawlerTypeEnum.SEARCH,
        save_option=SaveDataOptionEnum.JSONL,
        keywords="Python\nAI\n数据分析",
    )

    cmd = manager._build_command(request)

    assert "--keywords" in cmd
    assert "Python,AI,数据分析" in cmd


def test_crawler_manager_build_backfill_command_targets_xhs_backfill_script() -> None:
    manager = CrawlerManager()

    cmd = manager._build_backfill_command("sqlite")

    assert cmd == [
        "uv",
        "run",
        "python",
        "tools/xhs_comment_backfill.py",
        "--save-data-option",
        "sqlite",
    ]


@pytest.mark.asyncio
async def test_crawler_manager_clears_runtime_state_after_process_exit() -> None:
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
    manager.process = _FakeExitedProcess()
    started: list[str] = []

    async def _fake_start_backfill_if_idle() -> bool:
        started.append("backfill")
        return True

    manager.start_backfill_if_idle = _fake_start_backfill_if_idle

    await manager._read_output()

    status_payload = manager.get_status()
    assert status_payload["status"] == "idle"
    assert status_payload["platform"] is None
    assert status_payload["crawler_type"] is None
    assert status_payload["started_at"] is None
    assert manager.process is None
    assert started == ["backfill"]


@pytest.mark.asyncio
async def test_crawler_manager_start_stops_backfill_before_new_task(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = CrawlerManager()
    captured: dict[str, object] = {}

    class _FakeBackfillProcess:
        def __init__(self) -> None:
            self.returncode = None
            self.signal_sent = None

        def poll(self):
            return self.returncode

        def send_signal(self, signum: int) -> None:
            self.signal_sent = signum
            self.returncode = 0

        def kill(self) -> None:
            self.returncode = -9

        def wait(self) -> int:
            return self.returncode or 0

    class _FakeCrawlerProcess:
        def __init__(self, args, **kwargs) -> None:
            captured["args"] = args
            captured["kwargs"] = kwargs
            self.stdout = _FakeStdout()

        def poll(self) -> None:
            return None

    def _fake_create_task(coro):
        coro.close()
        return _DummyTask()

    manager.backfill_process = _FakeBackfillProcess()
    monkeypatch.setattr(crawler_manager_module.subprocess, "Popen", _FakeCrawlerProcess)
    monkeypatch.setattr(crawler_manager_module.asyncio, "create_task", _fake_create_task)

    request = CrawlerStartRequest(
        platform=PlatformEnum.XHS,
        login_type=LoginTypeEnum.QRCODE,
        crawler_type=CrawlerTypeEnum.SEARCH,
        save_option=SaveDataOptionEnum.SQLITE,
        keywords="test",
    )

    started = await manager.start(request)

    assert started is True
    assert captured["args"][0:4] == ["uv", "run", "python", "main.py"]
    assert manager._backfill_save_option == "sqlite"


@pytest.mark.asyncio
async def test_crawler_manager_handles_qrcode_marker_in_remaining_output() -> None:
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

    class _FakeProcess:
        def __init__(self) -> None:
            self.returncode = 0
            self.stdout = _SequencedStdout(
                remaining="MEDIACRAWLER_QRCODE::abc123\n"
            )
            self._first_poll = True

        def poll(self):
            if self._first_poll:
                self._first_poll = False
                return None
            return 0

    manager.process = _FakeProcess()
    started: list[str] = []

    async def _fake_start_backfill_if_idle() -> bool:
        started.append("backfill")
        return True

    manager.start_backfill_if_idle = _fake_start_backfill_if_idle

    await manager._read_output()

    assert any("前端弹窗" in log.message for log in manager.logs)
    assert manager.logs[0].message == "二维码已生成，请在前端弹窗中扫码登录。"
    assert started == ["backfill"]


class _FakeRunningProcess:
    def __init__(self) -> None:
        self.returncode = None
        self.stdout = _FakeStdout()
        self.kill_called = False
        self.wait_called = False
        self.signal_sent = None

    def poll(self):
        return None if not self.kill_called else self.returncode

    def send_signal(self, signum: int) -> None:
        self.signal_sent = signum

    def kill(self) -> None:
        self.kill_called = True
        self.returncode = -9

    def wait(self) -> int:
        self.wait_called = True
        return self.returncode


@pytest.mark.asyncio
async def test_crawler_manager_stop_reaps_killed_process(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = CrawlerManager()
    process = _FakeRunningProcess()
    manager.process = process
    manager.status = "running"
    manager.started_at = datetime(2025, 1, 1)
    manager.current_config = CrawlerStartRequest(
        platform=PlatformEnum.XHS,
        login_type=LoginTypeEnum.QRCODE,
        crawler_type=CrawlerTypeEnum.SEARCH,
        save_option=SaveDataOptionEnum.JSONL,
        keywords="test",
    )
    manager._read_task = asyncio.create_task(asyncio.sleep(10))

    async def _fast_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(crawler_manager_module.asyncio, "sleep", _fast_sleep)

    stopped = await manager.stop()

    assert stopped is True
    assert process.signal_sent is not None
    assert process.kill_called is True
    assert process.wait_called is True
    assert process.stdout.closed is True
    assert manager.process is None
    assert manager.started_at is None
    assert manager.current_config is None
    assert manager._read_task is None


@pytest.mark.asyncio
async def test_crawler_manager_stop_restarts_backfill_after_task_stops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = CrawlerManager()
    process = _FakeRunningProcess()
    manager.process = process
    manager.status = "running"
    manager.started_at = datetime(2025, 1, 1)
    manager.current_config = CrawlerStartRequest(
        platform=PlatformEnum.XHS,
        login_type=LoginTypeEnum.QRCODE,
        crawler_type=CrawlerTypeEnum.SEARCH,
        save_option=SaveDataOptionEnum.SQLITE,
        keywords="test",
    )
    manager._read_task = asyncio.create_task(asyncio.sleep(10))
    restarted: list[str] = []

    async def _fast_sleep(_: float) -> None:
        return None

    async def _fake_start_backfill_if_idle_locked() -> bool:
        restarted.append("backfill")
        return True

    monkeypatch.setattr(crawler_manager_module.asyncio, "sleep", _fast_sleep)
    monkeypatch.setattr(manager, "_start_backfill_if_idle_locked", _fake_start_backfill_if_idle_locked)

    stopped = await manager.stop()

    assert stopped is True
    assert restarted == ["backfill"]


@pytest.mark.asyncio
async def test_crawler_manager_read_output_restarts_backfill_after_process_exit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = CrawlerManager()
    manager.status = "running"
    manager.started_at = datetime(2025, 1, 1)
    manager.current_config = CrawlerStartRequest(
        platform=PlatformEnum.XHS,
        login_type=LoginTypeEnum.QRCODE,
        crawler_type=CrawlerTypeEnum.SEARCH,
        save_option=SaveDataOptionEnum.SQLITE,
        keywords="test",
    )
    manager.process = _FakeExitedProcess()
    restarted: list[str] = []

    async def _fake_start_backfill_if_idle() -> bool:
        restarted.append("backfill")
        return True

    monkeypatch.setattr(manager, "start_backfill_if_idle", _fake_start_backfill_if_idle)

    await manager._read_output()

    assert restarted == ["backfill"]


@pytest.mark.asyncio
async def test_api_lifespan_starts_and_stops_backfill(monkeypatch: pytest.MonkeyPatch) -> None:
    api_main = importlib.import_module("api.main")
    lifecycle_events: list[str] = []

    async def _fake_start_backfill_if_idle() -> bool:
        lifecycle_events.append("start")
        return True

    async def _fake_stop_backfill() -> bool:
        lifecycle_events.append("stop")
        return True

    monkeypatch.setattr(api_main, "init_auth_database", lambda: lifecycle_events.append("init"))
    monkeypatch.setattr(
        api_main,
        "crawler_manager",
        SimpleNamespace(
            start_backfill_if_idle=_fake_start_backfill_if_idle,
            stop_backfill=_fake_stop_backfill,
        ),
    )

    async with api_main.lifespan(SimpleNamespace()):
        lifecycle_events.append("yield")

    assert lifecycle_events == ["init", "start", "yield", "stop"]


@pytest.mark.asyncio
async def test_db_close_disposes_cached_engines(monkeypatch: pytest.MonkeyPatch) -> None:
    disposed: list[str] = []

    class _FakeEngine:
        def __init__(self, name: str) -> None:
            self.name = name

        async def dispose(self) -> None:
            disposed.append(self.name)

    monkeypatch.setattr(
        db_session_module,
        "_engines",
        {
            "sqlite": _FakeEngine("sqlite"),
            "postgres": _FakeEngine("postgres"),
        },
    )

    await database_module.close()

    assert disposed == ["sqlite", "postgres"]
    assert db_session_module._engines == {}


def test_app_runner_returns_force_exit_code_on_cancel() -> None:
    from tools.app_runner import run

    cleanup_called = False

    async def _main() -> None:
        raise asyncio.CancelledError()

    async def _cleanup() -> None:
        nonlocal cleanup_called
        cleanup_called = True

    with pytest.raises(SystemExit) as exc_info:
        run(_main, _cleanup, force_exit_code=130)

    assert exc_info.value.code == 130
    assert cleanup_called is True


def test_tieba_detail_mode_uses_runtime_config_list() -> None:
    signature = inspect.signature(TieBaCrawler.get_specified_notes)

    assert signature.parameters["note_id_list"].default is None
