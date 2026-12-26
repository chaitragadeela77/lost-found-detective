"""Retry helper with exponential backoff, jitter, and optional total deadline."""

import random
import time
from typing import Callable, TypeVar

from app.matching_config import (
    GEMINI_BACKOFF_BASE_SECONDS,
    GEMINI_BACKOFF_MAX_SECONDS,
    GEMINI_MAX_RETRIES,
)

T = TypeVar("T")


def _is_retryable_gemini_error(exc: Exception) -> bool:
    """Detect HTTP 429 / quota / transient 503 errors from google-genai."""
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status_code in (429, 500, 502, 503, 504):
        return True
    msg = str(exc).lower()
    return any(
        token in msg
        for token in ("429", "rate limit", "resource_exhausted", "quota", "unavailable", "timeout")
    )


def call_with_backoff(
    fn: Callable[[], T],
    *,
    max_retries: int = GEMINI_MAX_RETRIES,
    base_delay: float = GEMINI_BACKOFF_BASE_SECONDS,
    max_delay: float = GEMINI_BACKOFF_MAX_SECONDS,
    deadline: float | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> T:
    """Execute a synchronous Gemini SDK call with exponential backoff and optional total deadline."""
    attempt = 0
    while True:
        try:
            return fn()
        except Exception as exc:
            if attempt >= max_retries or not _is_retryable_gemini_error(exc):
                raise
            delay = min(max_delay, base_delay * (2**attempt))
            jitter = random.uniform(0.0, 0.25 * delay)
            wait_for = delay + jitter
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0.25:
                    raise TimeoutError("Gemini call exceeded total timeout budget.") from exc
                wait_for = min(wait_for, remaining - 0.1)
                if wait_for <= 0:
                    raise TimeoutError("Gemini call exceeded total timeout budget.") from exc
            sleep_fn(wait_for)
            attempt += 1
