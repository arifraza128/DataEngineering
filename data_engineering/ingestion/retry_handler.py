"""Retry handler with exponential backoff, jitter, and rate limiting (Phase 6)."""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


class RateLimiter:
    """Simple token-interval rate limiter per source."""

    def __init__(self, calls_per_minute: int = 60) -> None:
        self.min_interval = 60.0 / max(1, calls_per_minute)
        self._last_call: float = 0.0

    def wait(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_call
        if elapsed < self.min_interval and self._last_call > 0:
            time.sleep(self.min_interval - elapsed)
        self._last_call = time.monotonic()


def execute_with_retry(
    func: Callable[[], T],
    *,
    max_attempts: int = 3,
    base_delay: float = 0.5,
    max_delay: float = 15.0,
    retry_exceptions: tuple[type[Exception], ...] = (Exception,),
    sleep_fn: Callable[[float], None] = time.sleep,
) -> T:
    """Execute callable with exponential backoff and full jitter."""
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return func()
        except retry_exceptions as exc:
            last_exc = exc
            if attempt >= max_attempts:
                break
            cap = min(max_delay, base_delay * (2 ** (attempt - 1)))
            delay = random.uniform(0.0, cap)
            sleep_fn(delay)
    assert last_exc is not None
    raise last_exc
