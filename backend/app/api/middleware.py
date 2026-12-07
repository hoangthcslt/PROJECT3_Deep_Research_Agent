"""
Security & Rate-Limiting Middleware for Mowsis Deep Research Agent (W7-3).

Provides:
- Per-client-IP sliding-window rate limiting on `/api/v1/*` endpoints
  (configured via `settings.api_rate_limit_per_minute`; set <= 0 to disable)
- Baseline HTTP security response headers (`X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`)
- Exempts `/health`, `/docs`, `/openapi.json` so Docker healthchecks and Swagger UI stay responsive
"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Any

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.config import settings


class RateLimitAndSecurityMiddleware(BaseHTTPMiddleware):
    """Sliding-window API rate limiter and baseline security headers."""

    def __init__(
        self,
        app: Any,
        *,
        requests_per_minute: int | None = None,
        window_seconds: float = 60.0,
    ) -> None:
        super().__init__(app)
        self._limit_override = requests_per_minute
        self._window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def reset(self) -> None:
        """Clear in-memory rate-limit counters (useful for test isolation)."""
        self._hits.clear()

    def _effective_limit(self) -> int:
        if self._limit_override is not None:
            return self._limit_override
        return int(settings.api_rate_limit_per_minute)

    @staticmethod
    def _client_key(request: Request) -> str:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip() or "unknown"
        return request.client.host if request.client else "unknown"

    @staticmethod
    def _attach_security_headers(response: Response) -> Response:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        path = request.url.path
        limit = self._effective_limit()

        if limit > 0 and path.startswith("/api/v1/"):
            now = time.monotonic()
            key = self._client_key(request)
            bucket = self._hits[key]
            cutoff = now - self._window_seconds
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                retry_after = max(1, int(self._window_seconds - (now - bucket[0])))
                resp = JSONResponse(
                    status_code=429,
                    content={
                        "detail": (
                            f"Rate limit exceeded ({limit} requests per {int(self._window_seconds)}s). "
                            "Please retry shortly."
                        )
                    },
                    headers={"Retry-After": str(retry_after)},
                )
                return self._attach_security_headers(resp)

            bucket.append(now)

        response = await call_next(request)
        return self._attach_security_headers(response)
