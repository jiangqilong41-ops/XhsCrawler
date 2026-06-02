# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/api/services/crawler_manager.py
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
from contextlib import suppress
from datetime import datetime
from pathlib import Path
import signal
import subprocess
from typing import List, Optional

import config as runtime_config
from ..schemas import CrawlerStartRequest, LogEntry, normalize_keywords


class CrawlerManager:
    """Crawler process manager"""

    _SENSITIVE_CLI_OPTIONS = frozenset({"--cookies"})
    _QRCODE_MARKER = "MEDIACRAWLER_QRCODE::"
    _BACKFILL_SUPPORTED_SAVE_OPTIONS = frozenset({"sqlite", "db", "postgres"})
    _DEFAULT_BACKFILL_SAVE_OPTION = "sqlite"

    def __init__(self):
        self._lock = asyncio.Lock()
        self.process: Optional[subprocess.Popen] = None
        self.backfill_process: Optional[subprocess.Popen] = None
        self.status = "idle"
        self.started_at: Optional[datetime] = None
        self.current_config: Optional[CrawlerStartRequest] = None
        self._backfill_save_option = self._DEFAULT_BACKFILL_SAVE_OPTION
        self.login_required = False
        self.login_state: Optional[str] = None
        self.login_message: Optional[str] = None
        self.login_qr_code: Optional[str] = None
        self.login_qr_code_version = 0
        self._log_id = 0
        self._logs: List[LogEntry] = []
        self._read_task: Optional[asyncio.Task] = None
        # Project root directory
        self._project_root = Path(__file__).parent.parent.parent
        # Log queue - for pushing to WebSocket
        self._log_queue: Optional[asyncio.Queue] = None

    @property
    def logs(self) -> List[LogEntry]:
        return self._logs

    def get_log_queue(self) -> asyncio.Queue:
        """Get or create log queue"""
        if self._log_queue is None:
            self._log_queue = asyncio.Queue()
        return self._log_queue

    def _create_log_entry(self, message: str, level: str = "info") -> LogEntry:
        """Create log entry"""
        self._log_id += 1
        entry = LogEntry(
            id=self._log_id,
            timestamp=datetime.now().strftime("%H:%M:%S"),
            level=level,
            message=message
        )
        self._logs.append(entry)
        # Keep last 500 logs
        if len(self._logs) > 500:
            self._logs = self._logs[-500:]
        return entry

    async def _push_log(self, entry: LogEntry):
        """Push log to queue"""
        if self._log_queue is not None:
            try:
                self._log_queue.put_nowait(entry)
            except asyncio.QueueFull:
                pass

    def _parse_log_level(self, line: str) -> str:
        """Parse log level"""
        line_upper = line.upper()
        if (
            "ERROR" in line_upper
            or "FAILED" in line_upper
            or "TRACEBACK" in line_upper
            or "EXCEPTION" in line_upper
            or "LOGINFAILEDERROR" in line_upper
        ):
            return "error"
        elif "WARNING" in line_upper or "WARN" in line_upper:
            return "warning"
        elif "SUCCESS" in line_upper or "完成" in line or "成功" in line:
            return "success"
        elif "DEBUG" in line_upper:
            return "debug"
        return "info"

    def _sanitize_command_for_log(self, cmd: list[str]) -> str:
        """脱敏命令行参数，避免把登录态写入日志。"""
        sanitized: list[str] = []
        skip_next = False

        for index, part in enumerate(cmd):
            if skip_next:
                skip_next = False
                continue

            option, has_inline_value, _ = part.partition("=")
            if option in self._SENSITIVE_CLI_OPTIONS:
                if has_inline_value:
                    sanitized.append(f"{option}=<redacted>")
                else:
                    sanitized.extend([part, "<redacted>"])
                    skip_next = index + 1 < len(cmd)
                continue

            sanitized.append(part)

        return " ".join(sanitized)

    def _clear_login_state(self) -> None:
        """清理扫码登录态，避免新任务读到旧二维码。"""
        self.login_required = False
        self.login_state = "idle"
        self.login_message = None
        self.login_qr_code = None
        self.login_qr_code_version = 0

    def _reset_runtime_state(self, *, clear_login_state: bool = True) -> None:
        """清理运行态，避免 API 暴露已结束任务的陈旧状态。"""
        self.process = None
        self.status = "idle"
        self.started_at = None
        self.current_config = None
        if clear_login_state:
            self._clear_login_state()

    def _set_login_state(
        self,
        state: Optional[str],
        *,
        required: bool,
        message: Optional[str] = None,
        qr_code: Optional[str] = None,
    ) -> None:
        """更新扫码登录态，供 WebUI 轮询展示。"""
        self.login_state = state
        self.login_required = required
        if message is not None:
            self.login_message = message
        if qr_code is not None:
            normalized_qr_code = qr_code or None
            if normalized_qr_code and normalized_qr_code != self.login_qr_code:
                self.login_qr_code_version += 1
            self.login_qr_code = normalized_qr_code

    def get_qrcode_payload(self) -> dict:
        """返回当前二维码数据，供前端按需拉取。"""
        return {
            "version": self.login_qr_code_version,
            "qr_code": self.login_qr_code,
        }

    def _handle_process_line(self, line: str) -> Optional[str]:
        """解析子进程输出中的结构化登录信息。"""
        if line.startswith(self._QRCODE_MARKER):
            qr_code = line.removeprefix(self._QRCODE_MARKER).strip()
            if qr_code:
                self._set_login_state(
                    "pending",
                    required=True,
                    message="二维码已生成，请使用手机客户端扫码登录。",
                    qr_code=qr_code,
                )
                return "二维码已生成，请在前端弹窗中扫码登录。"
            return None

        detailed_login_message = self._extract_login_failure_message(line)
        if detailed_login_message:
            self._set_login_state(
                "failed",
                required=False,
                message=detailed_login_message,
                qr_code="",
            )
            return line

        lower_line = line.lower()
        if "waiting for scan code login" in lower_line or "waiting for scan code" in lower_line:
            self._set_login_state(
                "pending",
                required=True,
                message="等待扫码登录，请使用手机客户端完成确认。",
            )
        elif "login successful" in lower_line or "login status confirmed" in lower_line:
            self._set_login_state(
                "completed",
                required=False,
                message="登录成功，爬虫任务继续执行。",
                qr_code="",
            )
        elif (
            "login xiaohongshu failed by qrcode login method" in lower_line
            or "login xiaohongshu failed by mobile login method" in lower_line
        ):
            self._set_login_state(
                "failed",
                required=False,
                message="扫码登录失败，请重新启动任务后再试。",
                qr_code="",
            )
        return line

    def _extract_login_failure_message(self, line: str) -> Optional[str]:
        if "LoginFailedError:" in line:
            _, _, detail = line.partition("LoginFailedError:")
            normalized_detail = detail.strip()
            return normalized_detail or "扫码登录失败，请重新启动任务后再试。"

        for marker in ("二维码登录失败", "手机号登录失败"):
            if marker in line:
                return line[line.index(marker):].strip()

        return None

    def _build_backfill_command(self, save_option: str) -> list[str]:
        return [
            "uv",
            "run",
            "python",
            "tools/xhs_comment_backfill.py",
            "--save-data-option",
            save_option,
        ]

    def _resolve_backfill_save_option(self) -> str:
        if self._backfill_save_option in self._BACKFILL_SUPPORTED_SAVE_OPTIONS:
            return self._backfill_save_option
        return self._DEFAULT_BACKFILL_SAVE_OPTION

    async def _stop_backfill_locked(self) -> bool:
        process = self.backfill_process
        if not process or process.poll() is not None:
            self.backfill_process = None
            return False

        entry = self._create_log_entry("Stopping XHS comment backfill process...", "info")
        await self._push_log(entry)
        try:
            process.send_signal(signal.SIGTERM)
            for _ in range(20):
                if process.poll() is not None:
                    break
                await asyncio.sleep(0.5)

            if process.poll() is None:
                process.kill()
                await asyncio.get_running_loop().run_in_executor(None, process.wait)
        finally:
            self.backfill_process = None

        entry = self._create_log_entry("XHS comment backfill process stopped", "info")
        await self._push_log(entry)
        return True

    async def stop_backfill(self) -> bool:
        async with self._lock:
            return await self._stop_backfill_locked()

    async def _start_backfill_if_idle_locked(self) -> bool:
        if self.process and self.process.poll() is None:
            return False
        if self.backfill_process and self.backfill_process.poll() is None:
            return False

        save_option = self._resolve_backfill_save_option()
        cmd = self._build_backfill_command(save_option)
        try:
            self.backfill_process = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                cwd=str(self._project_root),
                env={
                    **os.environ,
                    "PYTHONUNBUFFERED": "1",
                    "UV_CACHE_DIR": ".uv-cache",
                },
            )
        except Exception as exc:
            entry = self._create_log_entry(
                f"Failed to start XHS comment backfill process: {exc}",
                "error",
            )
            await self._push_log(entry)
            self.backfill_process = None
            return False

        entry = self._create_log_entry(
            f"Started XHS comment backfill: {' '.join(cmd)}",
            "info",
        )
        await self._push_log(entry)
        return True

    async def start_backfill_if_idle(self) -> bool:
        async with self._lock:
            return await self._start_backfill_if_idle_locked()

    async def start(self, config: CrawlerStartRequest) -> bool:
        """Start crawler process"""
        async with self._lock:
            if self.process and self.process.poll() is None:
                return False
            if config.save_option.value in self._BACKFILL_SUPPORTED_SAVE_OPTIONS:
                self._backfill_save_option = config.save_option.value
            await self._stop_backfill_locked()

            # Clear old logs
            self._logs = []
            self._log_id = 0

            # Clear pending queue (don't replace object to avoid WebSocket broadcast coroutine holding old queue reference)
            if self._log_queue is None:
                self._log_queue = asyncio.Queue()
            else:
                try:
                    while True:
                        self._log_queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass

            # Build command line arguments
            cmd = self._build_command(config)
            self._clear_login_state()

            # Log start information
            entry = self._create_log_entry(
                f"Starting crawler: {self._sanitize_command_for_log(cmd)}",
                "info",
            )
            await self._push_log(entry)

            try:
                # Start subprocess
                self.process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding='utf-8',
                    bufsize=1,
                    cwd=str(self._project_root),
                    env={
                        **os.environ,
                        "PYTHONUNBUFFERED": "1",
                        "MEDIACRAWLER_EMIT_QRCODE_TO_STDOUT": "1",
                        "MEDIACRAWLER_SUPPRESS_QRCODE_PREVIEW": "1",
                    },
                )

                self.status = "running"
                self.started_at = datetime.now()
                self.current_config = config
                runtime_config.SAVE_DATA_OPTION = config.save_option.value

                entry = self._create_log_entry(
                    f"Crawler started on platform: {config.platform.value}, type: {config.crawler_type.value}",
                    "success"
                )
                await self._push_log(entry)

                # Start log reading task
                self._read_task = asyncio.create_task(self._read_output())

                return True
            except Exception as e:
                self.status = "error"
                self._clear_login_state()
                entry = self._create_log_entry(f"Failed to start crawler: {str(e)}", "error")
                await self._push_log(entry)
                await self._start_backfill_if_idle_locked()
                return False

    async def stop(self) -> bool:
        """Stop crawler process"""
        async with self._lock:
            if not self.process or self.process.poll() is not None:
                return False

            process = self.process
            self.status = "stopping"
            entry = self._create_log_entry("Sending SIGTERM to crawler process...", "warning")
            await self._push_log(entry)

            try:
                process.send_signal(signal.SIGTERM)

                # Wait for graceful exit (up to 15 seconds)
                for _ in range(30):
                    if process.poll() is not None:
                        break
                    await asyncio.sleep(0.5)

                # If still not exited, force kill
                if process.poll() is None:
                    entry = self._create_log_entry("Process not responding, sending SIGKILL...", "warning")
                    await self._push_log(entry)
                    process.kill()
                    await asyncio.get_running_loop().run_in_executor(None, process.wait)

                entry = self._create_log_entry("Crawler process terminated", "info")
                await self._push_log(entry)

            except Exception as e:
                entry = self._create_log_entry(f"Error stopping crawler: {str(e)}", "error")
                await self._push_log(entry)
            finally:
                stdout = getattr(process, "stdout", None)
                if stdout and hasattr(stdout, "close"):
                    with suppress(Exception):
                        stdout.close()

            # Cancel log reading task
            if self._read_task:
                self._read_task.cancel()
                with suppress(asyncio.CancelledError):
                    await self._read_task
                self._read_task = None

            self._reset_runtime_state()
            await self._start_backfill_if_idle_locked()

            return True

    def get_status(self) -> dict:
        """Get current status"""
        return {
            "status": self.status,
            "platform": self.current_config.platform.value if self.current_config else None,
            "crawler_type": self.current_config.crawler_type.value if self.current_config else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "error_message": None,
            "login_required": self.login_required,
            "login_state": self.login_state,
            "login_message": self.login_message,
            "login_qr_code_version": self.login_qr_code_version,
        }

    def _build_command(self, config: CrawlerStartRequest) -> list:
        """Build main.py command line arguments"""
        cmd = ["uv", "run", "python", "main.py"]
        normalized_keywords = normalize_keywords(config.keywords)

        cmd.extend(["--platform", config.platform.value])
        cmd.extend(["--lt", config.login_type.value])
        cmd.extend(["--type", config.crawler_type.value])
        cmd.extend(["--save_data_option", config.save_option.value])

        # Pass different arguments based on crawler type
        if config.crawler_type.value == "search" and normalized_keywords:
            cmd.extend(["--keywords", normalized_keywords])
        elif config.crawler_type.value == "detail" and config.specified_ids:
            cmd.extend(["--specified_id", config.specified_ids])
        elif config.crawler_type.value == "creator" and config.creator_ids:
            cmd.extend(["--creator_id", config.creator_ids])

        if config.start_page != 1:
            cmd.extend(["--start", str(config.start_page)])

        cmd.extend(["--get_comment", "true" if config.enable_comments else "false"])
        cmd.extend(["--get_sub_comment", "true" if config.enable_sub_comments else "false"])

        if config.cookies:
            cmd.extend(["--cookies", config.cookies])

        cmd.extend(["--headless", "true" if config.headless else "false"])
        cmd.extend([
            "--enable_humanized_behavior",
            "true" if config.enable_humanized_behavior else "false",
        ])
        cmd.extend(["--humanized_strategy", config.humanized_strategy.value])

        return cmd

    async def _read_output(self):
        """Asynchronously read process output"""
        loop = asyncio.get_event_loop()

        try:
            while self.process and self.process.poll() is None:
                # Read a line in thread pool
                line = await loop.run_in_executor(
                    None, self.process.stdout.readline
                )
                if line:
                    line = line.strip()
                    if line:
                        line = self._handle_process_line(line)
                        if not line:
                            continue
                        level = self._parse_log_level(line)
                        entry = self._create_log_entry(line, level)
                        await self._push_log(entry)

            # Read remaining output
            if self.process and self.process.stdout:
                remaining = await loop.run_in_executor(
                    None, self.process.stdout.read
                )
                if remaining:
                    for line in remaining.strip().split('\n'):
                        if line.strip():
                            line = self._handle_process_line(line.strip())
                            if not line:
                                continue
                            level = self._parse_log_level(line)
                            entry = self._create_log_entry(line, level)
                            await self._push_log(entry)

            # Process ended
            if self.status == "running":
                exit_code = self.process.returncode if self.process else -1
                if exit_code != 0 and self.login_state == "completed":
                    self._clear_login_state()

                preserve_login_state = self.login_state == "failed"
                if self.login_state == "failed":
                    entry = self._create_log_entry("Crawler exited after login failure", "warning")
                elif exit_code == 0:
                    entry = self._create_log_entry("Crawler completed successfully", "success")
                else:
                    if self.login_required or self.login_state == "pending":
                        self._set_login_state(
                            "failed",
                            required=False,
                            message="任务已结束，扫码登录未完成或已中断。",
                            qr_code="",
                        )
                        preserve_login_state = True
                    entry = self._create_log_entry(f"Crawler exited with code: {exit_code}", "warning")
                await self._push_log(entry)
                self._reset_runtime_state(clear_login_state=not preserve_login_state)
                await self.start_backfill_if_idle()

        except asyncio.CancelledError:
            pass
        except Exception as e:
            entry = self._create_log_entry(f"Error reading output: {str(e)}", "error")
            await self._push_log(entry)
        finally:
            self._read_task = None


# Global singleton
crawler_manager = CrawlerManager()
