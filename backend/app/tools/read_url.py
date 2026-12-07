"""
Tool: read_url — Web content scraper with SSRF protection (W3-4).

Guards:
- Strict SSRF protection: blocks private, loopback, link-local, multicast, and cloud metadata IPs
- Safe redirect handling: re-verifies destination IP on each redirect hop
- Maximum payload limit (default: 5 MB)
- Timeout limits (connect: 5s, read: 15s)
- Content-type validation (text/html, text/plain, text/markdown)
- HTML sanitization: strips scripts, styles, nav, footer, headers, and comments
"""

from __future__ import annotations

import ipaddress
import logging
import socket
from datetime import UTC, datetime
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from app.models.schemas import WebScrapeResult
from app.tools.cache import get_cached_search, set_cached_search

logger = logging.getLogger(__name__)

_DEFAULT_MAX_BYTES = 5 * 1024 * 1024  # 5 MB
_ALLOWED_CONTENT_TYPES = ("text/html", "text/plain", "text/markdown", "application/xhtml+xml")


class SSRFProtectionError(RuntimeError):
    """Raised when an outbound URL resolves to a prohibited internal/private IP address."""


def validate_url_safety(url: str) -> None:
    """
    Validate that target URL uses http/https and does not resolve to private or loopback IPs.
    Raises `SSRFProtectionError` or `ValueError`.
    """
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Prohibited URL scheme: {parsed.scheme!r}. Only http and https are allowed.")

    hostname = parsed.hostname
    if not hostname:
        raise ValueError("URL is missing a valid hostname.")

    # Block well-known internal hostnames directly
    lower_host = hostname.lower()
    if lower_host in ("localhost", "127.0.0.1", "::1", "metadata.google.internal"):
        raise SSRFProtectionError(f"Access to loopback/metadata host blocked: {hostname}")

    # Resolve IP addresses
    try:
        addr_info = socket.getaddrinfo(hostname, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve hostname {hostname}: {exc}") from exc

    for item in addr_info:
        ip_str = item[4][0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError:
            continue

        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
            or ip_obj.is_unspecified
        ):
            raise SSRFProtectionError(
                f"URL {url!r} resolves to prohibited internal/private IP address: {ip_str}"
            )


def sanitize_html(html_text: str) -> tuple[str, str]:
    """
    Clean HTML text: strips scripts/styles/nav/footers and returns (title, clean_text).
    """
    soup = BeautifulSoup(html_text, "html.parser")

    # Extract title
    title = soup.title.string.strip() if soup.title and soup.title.string else "Untitled"

    # Remove non-content tags
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "iframe", "svg"]):
        tag.decompose()

    # Extract clean text
    body = soup.body or soup
    text = body.get_text(separator="\n", strip=True)

    # Clean redundant whitespace lines
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    clean_text = "\n\n".join(lines)
    return title, clean_text


async def read_url(
    url: str,
    max_bytes: int = _DEFAULT_MAX_BYTES,
    timeout_seconds: float = 15.0,
    client: httpx.AsyncClient | None = None,
    use_cache: bool | None = None,
) -> WebScrapeResult:
    """
    Fetch and sanitize web page content into clean text for LLM consumption.
    Validates against SSRF before connecting (and before cache lookup) and after each redirect.
    """
    now = datetime.now(UTC).isoformat()

    # Initial SSRF check (ALWAYS runs before cache lookup)
    try:
        validate_url_safety(url)
    except (SSRFProtectionError, ValueError) as exc:
        logger.warning("SSRF or invalid URL blocked for %s: %s", url, exc)
        return WebScrapeResult(
            url=url,
            title="Blocked: SSRF protection",
            full_text="",
            extracted_date=now,
        )

    cache_enabled = (client is None) if use_cache is None else use_cache
    if cache_enabled:
        cached = get_cached_search("read_url", url, max_age_seconds=86400)
        if cached and isinstance(cached, list) and isinstance(cached[0], dict):
            entry = cached[0]
            logger.debug("read_url cache hit for %s", url)
            return WebScrapeResult(
                url=url,
                title=str(entry.get("title") or "Untitled"),
                full_text=str(entry.get("full_text") or ""),
                extracted_date=str(entry.get("extracted_date") or now),
            )

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) MowsisDeepResearchAgent/1.0",
        "Accept": "text/html,text/plain,application/xhtml+xml;q=0.9,*/*;q=0.8",
    }

    async def _fetch(c: httpx.AsyncClient) -> tuple[str, str]:
        current_url = url
        hops = 0

        while hops < 5:
            # Re-validate destination on each redirect hop
            validate_url_safety(current_url)

            resp = await c.get(
                current_url,
                headers=headers,
                timeout=timeout_seconds,
                follow_redirects=False,
            )

            # Check redirect status
            if resp.status_code in (301, 302, 303, 307, 308):
                location = resp.headers.get("Location")
                if not location:
                    break
                # Handle relative redirects
                current_url = str(httpx.URL(current_url).join(location))
                hops += 1
                continue

            if resp.status_code != 200:
                logger.warning("read_url returned status %d for %s", resp.status_code, current_url)
                return f"Error: HTTP {resp.status_code}", ""

            # Check Content-Type
            content_type = resp.headers.get("Content-Type", "").lower()
            if not any(allowed in content_type for allowed in _ALLOWED_CONTENT_TYPES):
                logger.warning("Unsupported content-type '%s' for %s", content_type, current_url)
                return "Error: Unsupported content-type", ""

            # Check content length
            raw_bytes = resp.content
            if len(raw_bytes) > max_bytes:
                logger.warning("Content length %d exceeds max %d for %s", len(raw_bytes), max_bytes, current_url)
                raw_bytes = raw_bytes[:max_bytes]

            html_text = raw_bytes.decode(resp.encoding or "utf-8", errors="replace")
            return sanitize_html(html_text)

        return "Error: Too many redirects", ""

    try:
        if client is not None:
            title, clean_text = await _fetch(client)
        else:
            async with httpx.AsyncClient() as default_client:
                title, clean_text = await _fetch(default_client)

        if cache_enabled and clean_text:
            set_cached_search(
                "read_url",
                url,
                [{"title": title, "full_text": clean_text, "extracted_date": now}],
            )

        return WebScrapeResult(
            url=url,
            title=title,
            full_text=clean_text,
            extracted_date=now,
        )

    except (SSRFProtectionError, ValueError) as exc:
        logger.warning("SSRF blocked during fetch of %s: %s", url, exc)
        return WebScrapeResult(
            url=url,
            title="Blocked: SSRF protection",
            full_text="",
            extracted_date=now,
        )
    except Exception as exc:
        logger.error("read_url failed for %s: %s", url, exc)
        return WebScrapeResult(
            url=url,
            title="Error: Could not read page",
            full_text="",
            extracted_date=now,
        )
