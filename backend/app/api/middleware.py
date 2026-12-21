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

import ipaddress
import time
from collections import defaultdict, deque
from typing import Any

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.config import settings

# Loopback + RFC 1918 / IPv6 ULA: where a reverse proxy we run (nginx container) can live.
_TRUSTED_PROXY_NETWORKS = tuple(
    ipaddress.ip_network(cidr)
    for cidr in ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "::1/128", "fc00::/7")
)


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
        self._last_sweep = time.monotonic()

    def reset(self) -> None:
        """Clear in-memory rate-limit counters (useful for test isolation)."""
        self._hits.clear()

    def _effective_limit(self) -> int:
        if self._limit_override is not None:
            return self._limit_override
        return int(settings.api_rate_limit_per_minute)

    @staticmethod
    def _is_trusted_proxy(host: str) -> bool:
        """Only a peer on loopback / a private network (e.g. the nginx container) may forward client IPs."""
        try:
            addr = ipaddress.ip_address(host)
        except ValueError:
            return False
        return any(addr in net for net in _TRUSTED_PROXY_NETWORKS)

    @classmethod
    def _client_key(cls, request: Request) -> str:
        peer = request.client.host if request.client else "unknown"
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded and cls._is_trusted_proxy(peer):
            # nginx `$proxy_add_x_forwarded_for` appends the address it saw last; earlier
            # entries are client-supplied and can be spoofed to dodge the limit.
            last_hop = forwarded.split(",")[-1].strip()
            return last_hop or peer
        return peer

    def _sweep_idle_buckets(self, now: float) -> None:
        """Drop buckets with no hit inside the window so `_hits` does not grow without bound."""
        if now - self._last_sweep < self._window_seconds:
            return
        self._last_sweep = now
        cutoff = now - self._window_seconds
        for key in [k for k, bucket in self._hits.items() if not bucket or bucket[-1] <= cutoff]:
            del self._hits[key]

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
            self._sweep_idle_buckets(now)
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
