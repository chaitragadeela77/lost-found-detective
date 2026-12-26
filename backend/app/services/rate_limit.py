"""Simple sliding-window per-user rate limiter."""

from collections import defaultdict, deque
import time

from fastapi import HTTPException, status

from app.claim_config import CLAIM_RATE_LIMIT_MAX_REQUESTS, CLAIM_RATE_LIMIT_WINDOW_SECONDS


class SlidingWindowRateLimiter:
    """In-memory per-user sliding-window rate limiter."""

    def __init__(
        self,
        max_requests: int = CLAIM_RATE_LIMIT_MAX_REQUESTS,
        window_seconds: int = CLAIM_RATE_LIMIT_WINDOW_SECONDS,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, user_id: str, now: float | None = None) -> None:
        ts = now if now is not None else time.monotonic()
        cutoff = ts - self.window_seconds
        bucket = self._hits[user_id]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many verification requests. Please wait a few minutes and try again.",
            )
        bucket.append(ts)

    def reset(self) -> None:
        self._hits.clear()


claim_rate_limiter = SlidingWindowRateLimiter()
upload_rate_limiter = SlidingWindowRateLimiter(max_requests=15, window_seconds=900)
report_rate_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=900)
ai_rate_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=900)
session_rate_limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=900)
handover_rate_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=900)
