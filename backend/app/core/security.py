"""HTTPS enforcement, security headers and per-IP rate limits (DECISIONS D7.7 to D7.9)."""

import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.errors import AppError

HSTS = "max-age=31536000; includeSubDomains"
ADMIN_CSP = (
    "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; "
    "frame-ancestors 'none'; base-uri 'none'"
)


class RateLimiter:
    """Sliding-window counters in memory. Per server process; see D7.9 and Q17."""

    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        self._now = now
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_seconds: float) -> bool:
        """Count one attempt; False when `limit` attempts already happened within the window."""
        now = self._now()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(now)
            if len(self._hits) > 100_000:  # bound memory under a flood of new addresses
                self._forget_old(now)
            return True

    def count(self, key: str, window_seconds: float) -> int:
        now = self._now()
        with self._lock:
            return sum(1 for t in self._hits.get(key, ()) if t > now - window_seconds)

    def clear(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def _forget_old(self, now: float) -> None:
        for key in [k for k, v in self._hits.items() if not v or v[-1] < now - 3600]:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()

# name: (setting with the limit, window in seconds)
IP_LIMITS: dict[str, tuple[str, int]] = {
    "code_request": ("ip_code_requests_per_hour", 3600),
    "code_check": ("ip_code_checks_per_10_min", 600),
    "refresh": ("ip_refreshes_per_10_min", 600),
}


def client_ip(request: Request) -> str:
    # Behind a proxy, uvicorn's --proxy-headers already put the real address here, and only
    # for proxies listed in FORWARDED_ALLOW_IPS (D7.7). Headers are never trusted directly.
    return request.client.host if request.client else "unknown"


def ip_limit(name: str) -> Callable[[Request], None]:
    """FastAPI dependency: too many attempts from one address answer 429."""
    setting, window = IP_LIMITS[name]

    def check(request: Request) -> None:
        limit = getattr(get_settings(), setting)
        if not limiter.hit(f"{name}:{client_ip(request)}", limit, window):
            raise AppError("rate_limited", "Too many attempts. Please try again later.", 429)

    return check


def install(app: FastAPI) -> None:
    """HTTPS-only in production, and security headers on every answer."""

    @app.middleware("http")
    async def security(request: Request, call_next):
        production = get_settings().app_env == "production"
        if (
            production
            and request.url.scheme != "https"
            and request.url.path not in {"/v1/health", "/v1/health/"}
        ):
            return JSONResponse(
                {"error": {"code": "https_required", "message": "Use https."}}, status_code=400
            )
        response = await call_next(request)
        headers = response.headers
        headers["X-Content-Type-Options"] = "nosniff"
        headers["X-Frame-Options"] = "DENY"
        headers["Referrer-Policy"] = "no-referrer"
        headers.setdefault("Cache-Control", "no-store")
        headers["Cross-Origin-Resource-Policy"] = "same-origin"
        if request.url.path.startswith("/admin"):
            headers["Content-Security-Policy"] = ADMIN_CSP
        if production:
            headers["Strict-Transport-Security"] = HSTS
        return response
