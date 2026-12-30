import ipaddress
import math
import time
from collections import OrderedDict, deque
from collections.abc import Callable

from fastapi import Request

from app.core.config import get_settings
from app.core.enums import ErrorCode
from app.core.errors import AppError


class InMemorySlidingWindowLimiter:
    """Bounded single-process sliding-window rate limiter with LRU/TTL eviction.

    Prevents memory exhaustion (OOM DoS) under spoofed or distributed key floods.
    Deploy with 1 worker process on free containers; switch to Redis when scaling horizontally.
    """

    def __init__(self) -> None:
        # key -> (timestamps deque, window_seconds)
        self._buckets: OrderedDict[str, tuple[deque[float], int]] = OrderedDict()
        self._ops_since_sweep = 0

    def _sweep_expired(self, now: float) -> None:
        stale_keys: list[str] = []
        for k, (bucket, win_sec) in self._buckets.items():
            cutoff = now - win_sec
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if not bucket:
                stale_keys.append(k)
        for k in stale_keys:
            self._buckets.pop(k, None)

    def check_and_record(
        self,
        key: str,
        *,
        limit: int,
        window_seconds: int,
        max_buckets: int = 10000,
    ) -> None:
        now = time.monotonic()
        self._ops_since_sweep += 1
        if self._ops_since_sweep >= 256 or len(self._buckets) >= max_buckets:
            self._sweep_expired(now)
            self._ops_since_sweep = 0

        entry = self._buckets.get(key)
        if entry is None:
            while len(self._buckets) >= max_buckets:
                self._buckets.popitem(last=False)
            bucket: deque[float] = deque()
            self._buckets[key] = (bucket, window_seconds)
        else:
            bucket, _ = entry
            self._buckets.move_to_end(key)

        cutoff = now - window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= limit:
            retry_after = max(1, math.ceil(window_seconds - (now - bucket[0])))
            raise AppError(
                code=ErrorCode.RATE_LIMITED,
                message=f"操作过于频繁，请 {retry_after} 秒后再试",
                status_code=429,
                details={"retry_after_seconds": retry_after},
            )
        bucket.append(now)

    def reset(self) -> None:
        self._buckets.clear()
        self._ops_since_sweep = 0

    @property
    def bucket_count(self) -> int:
        return len(self._buckets)


_limiter = InMemorySlidingWindowLimiter()


def reset_rate_limiter() -> None:
    _limiter.reset()


def get_limiter_bucket_count() -> int:
    return _limiter.bucket_count


def _sanitize_ip(raw: str) -> str | None:
    candidate = raw.strip()
    if not candidate or len(candidate) > 64:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def extract_client_ip(request: Request) -> str:
    """Safely extract client IP without trusting client-spoofable X-Forwarded-For prefixes.

    - When TRUSTED_PROXY_COUNT == 0: ignore X-Forwarded-For completely and use peer socket IP.
    - When TRUSTED_PROXY_COUNT == N > 0: select the N-th entry from the RIGHT of X-Forwarded-For
      (where trusted reverse proxies append the real client IP).
    """
    trusted_hops = get_settings().TRUSTED_PROXY_COUNT
    if trusted_hops > 0:
        forwarded = request.headers.get("X-Forwarded-For", "")
        if forwarded:
            parts = [p.strip() for p in forwarded.split(",") if p.strip()]
            if parts:
                idx = max(0, len(parts) - trusted_hops)
                parsed = _sanitize_ip(parts[idx])
                if parsed:
                    return parsed

    if request.client and request.client.host:
        return _sanitize_ip(request.client.host) or request.client.host[:64]
    return "unknown"


def enforce_rate_limit(
    *,
    scope: str,
    subject: str,
    limit: int,
    window_seconds: int,
) -> None:
    settings = get_settings()
    if not settings.RATE_LIMIT_ENABLED:
        return
    _limiter.check_and_record(
        f"{scope}:{subject}",
        limit=limit,
        window_seconds=window_seconds,
        max_buckets=settings.RATE_LIMIT_MAX_BUCKETS,
    )


def ip_rate_limit_dependency(
    *,
    scope: str,
    limit_getter: Callable[[], int],
    window_seconds: int = 60,
) -> Callable[[Request], None]:
    def _dep(request: Request) -> None:
        enforce_rate_limit(
            scope=scope,
            subject=extract_client_ip(request),
            limit=limit_getter(),
            window_seconds=window_seconds,
        )

    return _dep
