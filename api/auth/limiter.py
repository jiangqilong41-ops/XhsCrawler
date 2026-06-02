from __future__ import annotations

from collections import defaultdict, deque
from threading import Lock
from time import time
from typing import Optional

from fastapi import Request


class LoginLimiter:
    BUSY_MESSAGE = "系统繁忙，请稍后重试"
    RATE_LIMIT_WINDOW = 60
    RATE_LIMIT_IP = 10
    RATE_LIMIT_DEVICE = 10
    RATE_LIMIT_ACCOUNT = 5
    FAIL_LOCK_THRESHOLD = 3
    FAIL_LOCK_DURATION = 300

    def __init__(self) -> None:
        self._lock = Lock()
        self._rate_counters: dict[str, deque[float]] = defaultdict(deque)
        self._failed_attempts: dict[str, deque[float]] = defaultdict(deque)
        self._locks: dict[str, float] = {}

    def get_client_ip(self, request: Request) -> str:
        forwarded_for = request.headers.get("x-forwarded-for", "").strip()
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    def get_device_id(self, request: Request) -> Optional[str]:
        return request.headers.get("X-Device-Id") or None

    def _prune_deque(self, items: deque[float], ttl_seconds: int) -> None:
        now = time()
        while items and now - items[0] > ttl_seconds:
            items.popleft()

    def _increment_counter(self, key: str, limit: int, ttl_seconds: int) -> int:
        items = self._rate_counters[key]
        self._prune_deque(items, ttl_seconds)
        items.append(time())
        if not items:
            return 0
        return len(items) - limit

    def _get_lock_key(self, username: str, device_id: Optional[str]) -> str:
        return f"{username}:{device_id or 'unknown'}"

    def _cleanup_locks(self) -> None:
        now = time()
        expired_keys = [key for key, expires_at in self._locks.items() if expires_at <= now]
        for key in expired_keys:
            self._locks.pop(key, None)

    def check_all_limits(
        self, username: str, ip: str, device_id: Optional[str]
    ) -> tuple[bool, Optional[str]]:
        with self._lock:
            self._cleanup_locks()
            lock_key = self._get_lock_key(username, device_id)
            locked_until = self._locks.get(lock_key)
            if locked_until is not None:
                retry_after = max(1, int(locked_until - time()))
                return False, f"登录失败次数过多，请 {retry_after} 秒后重试"

            over_ip = self._increment_counter(
                f"ip:{ip}", self.RATE_LIMIT_IP, self.RATE_LIMIT_WINDOW
            )
            if over_ip > 0:
                return False, f"同一 IP 登录过于频繁，请 {self.RATE_LIMIT_WINDOW} 秒后重试"

            if device_id:
                over_device = self._increment_counter(
                    f"device:{device_id}",
                    self.RATE_LIMIT_DEVICE,
                    self.RATE_LIMIT_WINDOW,
                )
                if over_device > 0:
                    return (
                        False,
                        f"设备登录过于频繁，请 {self.RATE_LIMIT_WINDOW} 秒后重试",
                    )

            over_account = self._increment_counter(
                f"account:{username}",
                self.RATE_LIMIT_ACCOUNT,
                self.RATE_LIMIT_WINDOW,
            )
            if over_account > 0:
                return False, f"同一账号登录过于频繁，请 {self.RATE_LIMIT_WINDOW} 秒后重试"
        return True, None

    def record_login_failure(
        self, username: str, ip: str, device_id: Optional[str]
    ) -> tuple[bool, Optional[str]]:
        with self._lock:
            self._cleanup_locks()
            fail_key = self._get_lock_key(username, device_id)
            items = self._failed_attempts[fail_key]
            self._prune_deque(items, self.FAIL_LOCK_DURATION)
            items.append(time())
            if len(items) >= self.FAIL_LOCK_THRESHOLD:
                self._locks[fail_key] = time() + self.FAIL_LOCK_DURATION
                items.clear()
                return True, f"登录失败次数过多，请 {self.FAIL_LOCK_DURATION} 秒后重试"

        return False, None

    def clear_login_failure(
        self, username: str, ip: str, device_id: Optional[str]
    ) -> None:
        with self._lock:
            fail_key = self._get_lock_key(username, device_id)
            self._failed_attempts.pop(fail_key, None)
            self._locks.pop(fail_key, None)

    def reset(self) -> None:
        with self._lock:
            self._rate_counters.clear()
            self._failed_attempts.clear()
            self._locks.clear()


login_limiter = LoginLimiter()
