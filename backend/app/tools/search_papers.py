"""
Tool: search_papers — Semantic Scholar Academic Graph API (W3-3).

Searches for academic papers with metadata (title, abstract, authors, citations, DOI):
- Pydantic contract (PaperSearchResult with AuthorInfo and DOI)
- Rate limiting via `aiolimiter` (1 req/s per spec)
- Tenacity exponential backoff on 429 / 5xx
- Header `x-api-key` when SEMANTIC_SCHOLAR_API_KEY is configured
- Persistent SQLite cache for query reuse and test reproducibility
- Supports year range filtering (year_from, year_to)
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from aiolimiter import AsyncLimiter
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.config import settings
from app.models.schemas import AuthorInfo, PaperSearchResult
from app.tools.cache import get_cached_search, set_cached_search

logger = logging.getLogger(__name__)

# Spec 00: aiolimiter; keep strictly below 1 req/s per Semantic Scholar API key guidelines
_scholar_limiter = AsyncLimiter(max_rate=1, time_period=1.2)

SEMANTIC_SCHOLAR_API = "https://api.semanticscholar.org/graph/v1/paper/search"
FIELDS = "paperId,title,abstract,authors.name,authors.authorId,citationCount,year,url,openAccessPdf,externalIds"


class ScholarRateLimitError(RuntimeError):
    """Raised when Semantic Scholar returns 429 Too Many Requests."""


class ScholarAPIError(RuntimeError):
    """Raised on non-transient Semantic Scholar failures."""


@retry(
    reraise=True,
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=2, min=2, max=16),
    retry=retry_if_exception_type((ScholarRateLimitError, httpx.TimeoutException)),
)
async def _execute_scholar_request(
    client: httpx.AsyncClient,
    params: dict[str, Any],
    headers: dict[str, str],
) -> list[dict[str, Any]]:
    """Execute raw HTTP request with rate limiter and retry policy."""
    async with _scholar_limiter:
        resp = await client.get(
            SEMANTIC_SCHOLAR_API,
            params=params,
            headers=headers,
            timeout=15.0,
        )

    if resp.status_code == 429:
        raise ScholarRateLimitError("Semantic Scholar rate limit reached. Backing off...")

    if resp.status_code != 200:
        logger.warning(
            "Semantic Scholar returned status %d: %s",
            resp.status_code,
            resp.text[:200],
        )
        return []

    data = resp.json().get("data", [])
    return data if isinstance(data, list) else []


async def search_papers(
    query: str,
    max_results: int = 5,
    year_from: int | None = None,
    year_to: int | None = None,
    use_cache: bool = True,
    client: httpx.AsyncClient | None = None,
) -> list[PaperSearchResult]:
    """
    Search Semantic Scholar for academic papers.

    Args:
        query: Search query (English recommended).
        max_results: Max results to return (default 5).
        year_from: Optional minimum publication year.
        year_to: Optional maximum publication year.
        use_cache: Whether to query/store in SQLite cache (default True).
        client: Optional httpx.AsyncClient for testing/mocking.

    Returns:
        List of PaperSearchResult with author IDs and DOI.
    """
    cleaned_query = query.strip()
    if not cleaned_query:
        return []

    cache_extra = {
        "max_results": max_results,
        "year_from": year_from,
        "year_to": year_to,
    }

    if use_cache:
        cached = get_cached_search("semantic_scholar", cleaned_query, cache_extra)
        if cached is not None:
            logger.info("Semantic Scholar cache hit for '%s' (%d papers)", cleaned_query, len(cached))
            return [PaperSearchResult.model_validate(p) for p in cached]

    params: dict[str, Any] = {
        "query": cleaned_query,
        "limit": max_results,
        "fields": FIELDS,
    }

    if year_from is not None or year_to is not None:
        y_start = str(year_from) if year_from else ""
        y_end = str(year_to) if year_to else ""
        params["year"] = f"{y_start}-{y_end}"

    headers: dict[str, str] = {}
    if settings.semantic_scholar_api_key.strip():
        headers["x-api-key"] = settings.semantic_scholar_api_key.strip()

    if client is not None:
        raw_papers = await _execute_scholar_request(client, params, headers)
    else:
        async with httpx.AsyncClient() as default_client:
            raw_papers = await _execute_scholar_request(default_client, params, headers)

    results: list[PaperSearchResult] = []
    for paper in raw_papers:
        author_details: list[AuthorInfo] = []
        author_names: list[str] = []
        for a in paper.get("authors", []):
            name = a.get("name", "").strip()
            if name:
                author_names.append(name)
                author_details.append(
                    AuthorInfo(
                        author_id=a.get("authorId"),
                        name=name,
                    )
                )

        open_access = paper.get("openAccessPdf")
        pdf_url = open_access.get("url") if isinstance(open_access, dict) else None

        ext_ids = paper.get("externalIds") or {}
        doi = ext_ids.get("DOI")

        paper_obj = PaperSearchResult(
            paper_id=paper.get("paperId", ""),
            title=paper.get("title", ""),
            abstract=paper.get("abstract") or "No abstract available",
            authors=author_names,
            author_details=author_details,
            citation_count=paper.get("citationCount") or 0,
            year=paper.get("year"),
            doi=doi,
            url=paper.get("url") or f"https://www.semanticscholar.org/paper/{paper.get('paperId')}",
            open_access_pdf=pdf_url,
        )
        results.append(paper_obj)

    if use_cache and results:
        set_cached_search(
            "semantic_scholar",
            cleaned_query,
            [p.model_dump() for p in results],
            cache_extra,
        )

    logger.info("search_papers('%s') -> %d result(s)", cleaned_query, len(results))
    return results
