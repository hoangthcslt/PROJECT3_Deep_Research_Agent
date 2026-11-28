"""
Tool: search_web — Tavily Search API (W3-3).

Searches the web for blog posts, documentation, technical articles, and benchmarks:
- Pydantic contract (WebSearchResult with title, url, snippet, relevance_score)
- Tenacity retry on transient failures
- Persistent SQLite cache for query reuse and test reproducibility
- Can inject mock client for unit testing
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from tavily import AsyncTavilyClient
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.config import settings
from app.models.schemas import WebSearchResult
from app.tools.cache import get_cached_search, set_cached_search

logger = logging.getLogger(__name__)


@retry(
    reraise=True,
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1.5, min=2, max=10),
    retry=retry_if_exception_type((TimeoutError, asyncio.TimeoutError, ConnectionError)),
)
async def _execute_tavily_search(
    client: AsyncTavilyClient,
    query: str,
    max_results: int,
) -> list[dict[str, Any]]:
    """Execute Tavily search call with tenacity retry."""
    response = await client.search(
        query=query,
        max_results=max_results,
        search_depth="advanced",
        include_answer=False,
    )
    results = response.get("results", []) if isinstance(response, dict) else []
    return results


async def search_web(
    query: str,
    max_results: int = 5,
    use_cache: bool = True,
    client: AsyncTavilyClient | None = None,
) -> list[WebSearchResult]:
    """
    Search the web using Tavily API for up-to-date technical content.

    Args:
        query: Search query string.
        max_results: Maximum results to retrieve (default 5).
        use_cache: Whether to use SQLite search cache (default True).
        client: Optional AsyncTavilyClient for testing/mocking.

    Returns:
        List of WebSearchResult with title, URL, snippet, and score.
    """
    cleaned_query = query.strip()
    if not cleaned_query:
        return []

    cache_extra = {"max_results": max_results}

    if use_cache:
        cached = get_cached_search("tavily", cleaned_query, cache_extra)
        if cached is not None:
            logger.info("Tavily cache hit for '%s' (%d results)", cleaned_query, len(cached))
            return [WebSearchResult.model_validate(r) for r in cached]

    tavily_client = client or AsyncTavilyClient(api_key=settings.tavily_api_key)

    try:
        raw_results = await _execute_tavily_search(tavily_client, cleaned_query, max_results)
    except Exception as exc:
        logger.error("Tavily search failed for '%s': %s", cleaned_query, exc)
        return []

    results: list[WebSearchResult] = []
    for item in raw_results:
        results.append(
            WebSearchResult(
                title=item.get("title", ""),
                url=item.get("url", ""),
                content_snippet=item.get("content", ""),
                relevance_score=float(item.get("score") or 0.0),
            )
        )

    if use_cache and results:
        set_cached_search(
            "tavily",
            cleaned_query,
            [r.model_dump() for r in results],
            cache_extra,
        )

    logger.info("search_web('%s') -> %d result(s)", cleaned_query, len(results))
    return results
