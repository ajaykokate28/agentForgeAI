import asyncio
import hashlib
import time
from collections import defaultdict

from redis.asyncio import Redis
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.config import Settings


class InMemoryRateLimitStore:
    def __init__(self) -> None:
        self._buckets: dict[str, tuple[int, float]] = {}
        self._lock = asyncio.Lock()

    async def increment(self, key: str, window_seconds: int) -> int:
        async with self._lock:
            now = time.monotonic()
            count, expires_at = self._buckets.get(key, (0, now + window_seconds))
            if now >= expires_at:
                count, expires_at = 0, now + window_seconds
            count += 1
            self._buckets[key] = (count, expires_at)
            return count


class RedisRateLimitStore:
    def __init__(self, url: str) -> None:
        self._redis = Redis.from_url(url, decode_responses=True)

    async def increment(self, key: str, window_seconds: int) -> int:
        count = await self._redis.incr(key)
        if count == 1:
            await self._redis.expire(key, window_seconds)
        return int(count)


def _privacy_safe_key(request: Request) -> str:
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer ") and len(authorization) > 7:
        subject = authorization.removeprefix(authorization[:7])
        identity = f"bearer:{subject}"
    else:
        identity = f"ip:{request.client.host if request.client else 'unknown'}"
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app) -> None:
        super().__init__(app)
        self.store = (
            RedisRateLimitStore(Settings.REDIS_URL)
            if Settings.REDIS_URL
            else InMemoryRateLimitStore()
        )

    async def dispatch(self, request: Request, call_next):
        if request.url.path in {"/health", "/health/live", "/health/ready"}:
            return await call_next(request)

        key = f"agentforge:rate:{_privacy_safe_key(request)}"
        try:
            count = await self.store.increment(
                key,
                Settings.RATE_LIMIT_WINDOW_SECONDS,
            )
        except Exception:
            if Settings.REDIS_URL:
                return JSONResponse(
                    status_code=503,
                    content={"detail": "Rate limiting service is unavailable."},
                )
            count = await InMemoryRateLimitStore().increment(
                key,
                Settings.RATE_LIMIT_WINDOW_SECONDS,
            )

        if count > Settings.RATE_LIMIT_REQUESTS:
            return JSONResponse(
                status_code=429,
                headers={"Retry-After": str(Settings.RATE_LIMIT_WINDOW_SECONDS)},
                content={"detail": "Rate limit exceeded. Please try again later."},
            )
        return await call_next(request)
