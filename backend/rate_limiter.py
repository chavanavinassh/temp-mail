"""Rate limiter instance and API-key sliding-window CI surge grace tracker."""
from __future__ import annotations

import time
from collections import defaultdict, deque

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)

# In-memory per-API-key/user sliding 60s window with 15% soft CI surge grace
_API_WINDOW_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def check_api_rate_limit(identity_key: str, limit_per_min: int) -> tuple[bool, dict[str, str]]:
    """
    Evaluate a sliding-window 60s request budget for an API key / user.
    Grants up to 15% temporary CI burst surge grace above `limit_per_min` with a
    soft warning header before enforcing hard HTTP 429 rejection.
    """
    if limit_per_min <= 0:
        return True, {}

    now = time.monotonic()
    cutoff = now - 60.0
    bucket = _API_WINDOW_BUCKETS[identity_key]
    while bucket and bucket[0] < cutoff:
        bucket.popleft()

    surge_ceiling = limit_per_min + max(1, int(limit_per_min * 0.15))
    current_count = len(bucket)
    if current_count >= surge_ceiling:
        headers = {
            "X-RateLimit-Limit": str(limit_per_min),
            "X-RateLimit-Remaining": "0",
            "X-RateLimit-Surge-Grace": "exhausted",
            "Retry-After": "10",
        }
        return False, headers

    bucket.append(now)
    remaining = max(0, limit_per_min - len(bucket))
    headers = {
        "X-RateLimit-Limit": str(limit_per_min),
        "X-RateLimit-Remaining": str(remaining),
    }
    if len(bucket) > limit_per_min:
        headers["X-RateLimit-Surge-Grace"] = f"active ({len(bucket)}/{surge_ceiling})"
    return True, headers

