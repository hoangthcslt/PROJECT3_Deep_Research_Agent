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
_DEFAULT_EMBEDDING_CACHE_DB = _CACHE_DIR / "embedding_cache.sqlite"
_EMBEDDING_CACHE_DB: Path | str = _DEFAULT_EMBEDDING_CACHE_DB
_DEFAULT_TRANSLATION_CACHE_DB = _CACHE_DIR / "translation_cache.sqlite"
_TRANSLATION_CACHE_DB: Path | str = _DEFAULT_TRANSLATION_CACHE_DB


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


# ── Persistent SQLite Embedding Cache (content-addressed by SHA-256) ──


def _get_embedding_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(_EMBEDDING_CACHE_DB))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS embedding_cache (
            cache_key TEXT PRIMARY KEY,
            model TEXT NOT NULL,
            dimension INTEGER NOT NULL,
            task_type TEXT NOT NULL,
            vector_json TEXT NOT NULL,
            created_at REAL NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def _make_embedding_key(model: str, dimension: int, task_type: str, text: str) -> str:
    raw = f"{model}:{dimension}:{task_type}:{text}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_cached_embeddings(
    model: str,
    dimension: int,
    task_type: str,
    texts: list[str],
    max_age_seconds: float = 86400 * 30,  # 30 days TTL
) -> dict[int, list[float]]:
    """Return mapping `{index: vector}` for texts already cached in SQLite."""
    if not texts:
        return {}
    keys = [_make_embedding_key(model, dimension, task_type, t) for t in texts]
    unique_keys = list(set(keys))
    found_by_key: dict[str, list[float]] = {}
    now = time.time()
    try:
        with _get_embedding_connection() as conn:
            # Query in batches of 200 to stay well under SQLite variable limits
            for i in range(0, len(unique_keys), 200):
                batch_keys = unique_keys[i : i + 200]
                placeholders = ",".join("?" for _ in batch_keys)
                cur = conn.execute(
                    f"SELECT cache_key, vector_json, created_at FROM embedding_cache WHERE cache_key IN ({placeholders})",  # noqa: S608
                    batch_keys,
                )
                for ckey, vec_json, created_at in cur.fetchall():
                    if now - created_at <= max_age_seconds:
                        vec = json.loads(vec_json)
                        if isinstance(vec, list) and len(vec) == dimension:
                            found_by_key[ckey] = vec
    except Exception as exc:
        logger.debug("Failed to read embedding cache: %s", exc)
        return {}

    return {idx: found_by_key[k] for idx, k in enumerate(keys) if k in found_by_key}


def set_cached_embeddings(
    model: str,
    dimension: int,
    task_type: str,
    texts: list[str],
    vectors: list[list[float]],
) -> None:
    """Persist computed embedding vectors into SQLite cache."""
    if not texts or len(texts) != len(vectors):
        return
    now = time.time()
    rows = [
        (
            _make_embedding_key(model, dimension, task_type, text),
            model,
            dimension,
            task_type,
            json.dumps(vec),
            now,
        )
        for text, vec in zip(texts, vectors, strict=True)
    ]
    try:
        with _get_embedding_connection() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO embedding_cache
                (cache_key, model, dimension, task_type, vector_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
    except Exception as exc:
        logger.debug("Failed to write embedding cache: %s", exc)


# ── Persistent SQLite Report Translation Cache (survives backend restart) ──


def _get_translation_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(_TRANSLATION_CACHE_DB))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS translation_cache (
            cache_key TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            slot_key TEXT NOT NULL,
            target_language TEXT NOT NULL,
            source_hash TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at REAL NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_translation_session_lang "
        "ON translation_cache (session_id, target_language, created_at)"
    )
    conn.commit()
    return conn


def make_translation_source_hash(source_markdown: str) -> str:
    """Content hash used to auto-invalidate cached translations when draft text changes."""
    return hashlib.sha256(source_markdown.encode("utf-8")).hexdigest()


def _make_translation_cache_key(
    session_id: str,
    slot_key: str,
    target_language: str,
    source_hash: str,
) -> str:
    raw = f"{session_id}:{slot_key}:{target_language}:{source_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_cached_translation(
    session_id: str,
    slot_key: str,
    target_language: str,
    source_markdown: str,
    max_age_seconds: float = 86400 * 30,
) -> dict[str, Any] | None:
    """Retrieve a cached translated draft matching exact session, slot, language, and source hash."""
    source_hash = make_translation_source_hash(source_markdown)
    key = _make_translation_cache_key(session_id, slot_key, target_language, source_hash)
    try:
        with _get_translation_connection() as conn:
            cur = conn.execute(
                "SELECT payload_json, created_at FROM translation_cache WHERE cache_key = ?",
                (key,),
            )
            row = cur.fetchone()
            if row is not None:
                payload_json, created_at = row
                if time.time() - created_at <= max_age_seconds:
                    data = json.loads(payload_json)
                    if isinstance(data, dict):
                        return data
    except Exception as exc:
        logger.debug("Failed to read translation cache for %s/%s: %s", session_id, slot_key, exc)
    return None


def set_cached_translation(
    session_id: str,
    slot_key: str,
    target_language: str,
    source_markdown: str,
    payload: dict[str, Any],
) -> None:
    """Persist a translated report payload in SQLite keyed by source content hash."""
    source_hash = make_translation_source_hash(source_markdown)
    key = _make_translation_cache_key(session_id, slot_key, target_language, source_hash)
    try:
        with _get_translation_connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO translation_cache
                (cache_key, session_id, slot_key, target_language, source_hash, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    key,
                    session_id,
                    slot_key,
                    target_language,
                    source_hash,
                    json.dumps(payload, ensure_ascii=False),
                    time.time(),
                ),
            )
    except Exception as exc:
        logger.debug("Failed to write translation cache for %s/%s: %s", session_id, slot_key, exc)


def clear_translation_cache(session_id: str | None = None) -> None:
    """Clear persisted translation cache entries for one session (or all when None)."""
    try:
        with _get_translation_connection() as conn:
            if session_id is None:
                conn.execute("DELETE FROM translation_cache")
            else:
                conn.execute("DELETE FROM translation_cache WHERE session_id = ?", (session_id,))
    except Exception as exc:
        logger.debug("Failed to clear translation cache for %s: %s", session_id, exc)
