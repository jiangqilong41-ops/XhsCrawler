from __future__ import annotations

from datetime import datetime, timedelta
from threading import Lock
from typing import Dict, Optional
from uuid import uuid4

from zoneinfo import ZoneInfo


LOCAL_TZ = ZoneInfo("Asia/Shanghai")


class SessionManager:
    SESSION_TTL_SECONDS = 7 * 24 * 3600
    EXEMPT_PERMISSIONS = {"管理员"}

    def __init__(self) -> None:
        self._lock = Lock()
        self._sessions: Dict[str, dict] = {}

    def is_exempt(self, permission: str) -> bool:
        return permission in self.EXEMPT_PERMISSIONS

    def _session_key(self, user_id: int, permission: str) -> str:
        return f"{user_id}:{permission}"

    def _now(self) -> datetime:
        return datetime.now(LOCAL_TZ)

    def _is_expired(self, session: dict) -> bool:
        expires_at = session.get("expires_at")
        return isinstance(expires_at, datetime) and expires_at <= self._now()

    def _next_expiration(self, now: datetime) -> datetime:
        return now.replace(microsecond=0) + timedelta(seconds=self.SESSION_TTL_SECONDS)

    def _cleanup_expired(self) -> None:
        expired_keys = [
            key for key, session in self._sessions.items() if self._is_expired(session)
        ]
        for key in expired_keys:
            self._sessions.pop(key, None)

    def create_session(
        self,
        user_id: int,
        username: str,
        permission: str,
        token: str,
        device_info: Optional[str] = None,
    ) -> tuple[Optional[dict], Optional[str]]:
        if self.is_exempt(permission):
            return None, str(uuid4())

        with self._lock:
            self._cleanup_expired()
            key = self._session_key(user_id, permission)
            old_session = self._sessions.get(key)
            session_id = str(uuid4())
            now = self._now()
            self._sessions[key] = {
                "session_id": session_id,
                "user_id": user_id,
                "username": username,
                "permission": permission,
                "token": token,
                "device_info": device_info,
                "created_at": now,
                "last_active_at": now,
                "expires_at": self._next_expiration(now),
            }
            return old_session, session_id

    def validate_session(self, user_id: int, permission: str, token: str) -> bool:
        if self.is_exempt(permission):
            return True

        with self._lock:
            self._cleanup_expired()
            session = self._sessions.get(self._session_key(user_id, permission))
            return bool(session and session.get("token") == token)

    def refresh_session_token(
        self, user_id: int, username: str, permission: str, token: str
    ) -> bool:
        if self.is_exempt(permission):
            return True

        with self._lock:
            self._cleanup_expired()
            key = self._session_key(user_id, permission)
            session = self._sessions.get(key)
            if session is None:
                return False
            now = self._now()
            session.update(
                {
                    "session_id": str(uuid4()),
                    "username": username,
                    "token": token,
                    "last_active_at": now,
                    "expires_at": self._next_expiration(now),
                }
            )
            return True

    def update_activity(self, user_id: int, permission: str) -> None:
        if self.is_exempt(permission):
            return

        with self._lock:
            key = self._session_key(user_id, permission)
            session = self._sessions.get(key)
            if session is None:
                return
            now = self._now()
            session["last_active_at"] = now
            session["expires_at"] = self._next_expiration(now)

    def revoke_session(self, user_id: int, permission: str) -> None:
        if self.is_exempt(permission):
            return

        with self._lock:
            self._sessions.pop(self._session_key(user_id, permission), None)

    def reset(self) -> None:
        with self._lock:
            self._sessions.clear()


session_manager = SessionManager()
