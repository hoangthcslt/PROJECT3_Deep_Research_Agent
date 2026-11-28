"""
SQLite-backed persistent cache for search queries (W3-3).
Caches Semantic Scholar and Tavily search responses to save quota,
avoid 429 rate limits, and provide reproducible test runs.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_CACHE_DIR = Path(__file__).resolve().parent.parent.parent / ".cache"
_CACHE_DIR.mkdir(parents=True, exist_ok=True)
_DEFAULT_CACHE_DB = _CACHE_DIR / "search_cache.sqlite"
_CACHE_DB: Path | str = _DEFAULT_CACHE_DB


def _get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(_CACHE_DB))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS search_cache (
            cache_key TEXT PRIMARY KEY,
            provider TEXT NOT NULL,
            query TEXT NOT NULL,
            response_json TEXT NOT NULL,
            created_at REAL NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def _make_key(provider: str, query: str, extra: dict[str, Any] | None = None) -> str:
    raw = f"{provider}:{query.strip().lower()}:{json.dumps(extra or {}, sort_keys=True)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_cached_search(
    provider: str,
    query: str,
    extra: dict[str, Any] | None = None,
    max_age_seconds: float = 86400 * 7,  # 7 days default TTL
) -> list[dict[str, Any]] | None:
    """Retrieve cached search results if present and within TTL."""
    key = _make_key(provider, query, extra)
    try:
        with _get_connection() as conn:
            cur = conn.execute(
                "SELECT response_json, created_at FROM search_cache WHERE cache_key = ?",
                (key,),
            )
            row = cur.fetchone()
            if row is not None:
                resp_json, created_at = row
                if time.time() - created_at <= max_age_seconds:
                    return json.loads(resp_json)
    except Exception as exc:
        logger.debug("Failed to read search cache for %s: %s", key, exc)
    return None


def set_cached_search(
    provider: str,
    query: str,
    results: list[dict[str, Any]],
    extra: dict[str, Any] | None = None,
) -> None:
    """Store search results into SQLite cache."""
    key = _make_key(provider, query, extra)
    try:
        with _get_connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO search_cache (cache_key, provider, query, response_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (key, provider, query, json.dumps(results), time.time()),
            )
    except Exception as exc:
        logger.debug("Failed to write search cache for %s: %s", key, exc)
