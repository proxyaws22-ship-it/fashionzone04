"""Admin authentication middleware and in-memory login rate limiter."""
from __future__ import annotations

import threading
import time

from Authentication.security import get_admin_from_token


class LoginRateLimiter:
    """Simple sliding-window limiter to slow brute-force admin login attempts."""

    def __init__(self, max_attempts: int = 10, window_seconds: int = 300) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._attempts: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def is_blocked(self, key: str) -> tuple[bool, int]:
        now = time.time()
        with self._lock:
            history = [ts for ts in self._attempts.get(key, []) if now - ts < self.window_seconds]
            self._attempts[key] = history
            if len(history) >= self.max_attempts:
                retry_after = max(1, int(self.window_seconds - (now - history[0])))
                return True, retry_after
            return False, 0

    def record_failure(self, key: str) -> None:
        now = time.time()
        with self._lock:
            history = [ts for ts in self._attempts.get(key, []) if now - ts < self.window_seconds]
            history.append(now)
            self._attempts[key] = history

    def clear(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)


login_limiter = LoginRateLimiter()


def extract_bearer_token(headers) -> str:
    auth = headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    cookie_header = headers.get("Cookie", "")
    for part in cookie_header.split(";"):
        part = part.strip()
        if part.startswith("fz04_admin_token="):
            return part.split("=", 1)[1].strip()
    return ""


def require_admin(headers) -> tuple[dict | None, str | None]:
    token = extract_bearer_token(headers)
    if not token:
        return None, "Authentication required. Please log in to the Admin Panel."
    admin = get_admin_from_token(token)
    if not admin:
        return None, "Session expired or invalid. Please log in again."
    return admin, None
