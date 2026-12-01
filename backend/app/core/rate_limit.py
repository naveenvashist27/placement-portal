"""Small in-memory sliding-window rate limiter, used as a FastAPI dependency on the auth endpoints.

State lives in process memory: it is per worker and resets on restart. That is fine for a single-instance deploy;
if you run several workers/instances, swap `_hits` for Redis.
"""

import threading
import time
from collections import deque

from fastapi import HTTPException, Request, status

from app.core.config import get_settings

_lock = threading.Lock()
_hits: dict[str, deque[float]] = {}
_last_sweep = 0.0


def client_ip(request: Request) -> str:
    """Caller IP. X-Forwarded-For is only honoured when TRUST_PROXY_HEADERS=true (i.e. behind Render/Railway/nginx)."""
    if get_settings().trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _sweep(now: float) -> None:
    """Drop idle keys so memory can't grow without bound."""
    global _last_sweep
    if now - _last_sweep < 300:
        return
    _last_sweep = now
    for key in [k for k, q in _hits.items() if not q or now - q[-1] > 3600]:
        _hits.pop(key, None)


def check_limit(key: str, limit: int, window_s: int) -> None:
    """Record a hit for `key`; raise 429 if it already has `limit` hits within the last `window_s` seconds."""
    if not get_settings().rate_limit_enabled:
        return
    now = time.monotonic()
    with _lock:
        _sweep(now)
        q = _hits.setdefault(key, deque())
        while q and now - q[0] > window_s:
            q.popleft()
        if len(q) >= limit:
            retry_after = max(1, int(window_s - (now - q[0])) + 1)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many attempts. Try again in {retry_after} seconds.",
                headers={"Retry-After": str(retry_after)},
            )
        q.append(now)


def rate_limit(name: str, limit: int, window_s: int):
    """Dependency factory: at most `limit` requests per `window_s` seconds per client IP for this endpoint group."""

    async def dependency(request: Request) -> None:
        check_limit(f"{name}:{client_ip(request)}", limit, window_s)

    return dependency


def reset_rate_limits() -> None:
    with _lock:
        _hits.clear()
