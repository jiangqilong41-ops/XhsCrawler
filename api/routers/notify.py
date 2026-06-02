# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/api/routers/notify.py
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
import json
import threading
import uuid
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Coroutine, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from ..auth import open_session, oauth2_scheme, validate_token_and_get_user


router = APIRouter(prefix="/notify", tags=["notify"])
MAX_CONNECTIONS_PER_USER = 10
HEARTBEAT_TIMEOUT_SECONDS = 30.0


def _serialize_sse_message(message: dict[str, Any]) -> str:
    return f"data: {json.dumps(message, ensure_ascii=False)}\n\n"


def _build_heartbeat_message() -> dict[str, str]:
    return {
        "type": "heartbeat",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


class SSEConnectionManager:
    def __init__(self) -> None:
        self.active_connections: dict[int, OrderedDict[str, asyncio.Queue]] = {}
        self._bound_loop: asyncio.AbstractEventLoop | None = None
        self._loop_lock = threading.Lock()

    def _bind_current_loop(self) -> None:
        loop = asyncio.get_running_loop()
        with self._loop_lock:
            self._bound_loop = loop

    def _get_bound_loop(self) -> asyncio.AbstractEventLoop | None:
        with self._loop_lock:
            loop = self._bound_loop
        if loop is not None and loop.is_closed():
            return None
        return loop

    def _run_coroutine_on_bound_loop(
        self, coroutine: Coroutine[Any, Any, Any], *, timeout: float = 2.0
    ) -> bool:
        loop = self._get_bound_loop()
        if loop is None or not loop.is_running():
            coroutine.close()
            return False

        try:
            future = asyncio.run_coroutine_threadsafe(coroutine, loop)
            future.result(timeout=timeout)
            return True
        except Exception:
            return False

    def _get_user_connections(
        self, user_id: int, *, create: bool = False
    ) -> OrderedDict[str, asyncio.Queue] | None:
        connections = self.active_connections.get(user_id)
        if connections is None and create:
            connections = OrderedDict()
            self.active_connections[user_id] = connections
        return connections

    @staticmethod
    def _drain_queue(queue: asyncio.Queue) -> None:
        while not queue.empty():
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                break

    def _remove_connection(
        self,
        user_id: int,
        connection_id: str,
        *,
        queue: asyncio.Queue | None = None,
    ) -> None:
        connections = self.active_connections.get(user_id)
        if connections is None:
            if queue is not None:
                self._drain_queue(queue)
            return

        if queue is None:
            queue = connections.pop(connection_id, None)

        if queue is not None:
            self._drain_queue(queue)
        if not connections:
            del self.active_connections[user_id]

    async def connect(self, user_id: int, connection_id: str) -> asyncio.Queue:
        self._bind_current_loop()
        connections = self._get_user_connections(user_id, create=True)
        assert connections is not None

        if len(connections) >= MAX_CONNECTIONS_PER_USER:
            oldest_conn_id, oldest_queue = connections.popitem(last=False)
            self._remove_connection(user_id, oldest_conn_id, queue=oldest_queue)

        queue = asyncio.Queue(maxsize=100)
        connections[connection_id] = queue
        return queue

    async def disconnect(self, user_id: int, connection_id: str) -> None:
        self._bind_current_loop()
        self._remove_connection(user_id, connection_id)

    async def send_message(
        self,
        user_id: int,
        message: dict[str, Any],
        exclude_connection_id: str | None = None,
    ) -> None:
        self._bind_current_loop()
        connections = self.active_connections.get(user_id)
        if not connections:
            return

        for conn_id, queue in list(connections.items()):
            if exclude_connection_id and conn_id == exclude_connection_id:
                continue
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:
                self._remove_connection(user_id, conn_id)

    def send_message_sync(
        self,
        user_id: int,
        message: dict[str, Any],
        *,
        exclude_connection_id: str | None = None,
        wait_after_seconds: float = 0,
    ) -> bool:
        async def _deliver() -> None:
            await self.send_message(
                user_id=user_id,
                message=message,
                exclude_connection_id=exclude_connection_id,
            )
            if wait_after_seconds > 0:
                await asyncio.sleep(wait_after_seconds)

        return self._run_coroutine_on_bound_loop(_deliver())


manager = SSEConnectionManager()


@router.get("/stream")
async def event_stream(
    connection_id: Optional[str] = Query(None),
    token: str = Depends(oauth2_scheme),
):
    with open_session() as db:
        current_user = validate_token_and_get_user(token, db)
        user_id = current_user.id

    if not connection_id:
        connection_id = str(uuid.uuid4())

    async def generate():
        queue = await manager.connect(user_id, connection_id)
        try:
            while True:
                try:
                    message = await asyncio.wait_for(
                        queue.get(), timeout=HEARTBEAT_TIMEOUT_SECONDS
                    )
                    yield _serialize_sse_message(message)
                except asyncio.TimeoutError:
                    yield _serialize_sse_message(_build_heartbeat_message())
        except asyncio.CancelledError:
            pass
        finally:
            await manager.disconnect(user_id, connection_id)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
