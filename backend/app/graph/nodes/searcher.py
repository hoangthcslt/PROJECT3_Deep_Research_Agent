"""
Node 2: Multi-Source Searcher
Executes academic searches (Semantic Scholar) and web searches (Tavily)
based on approved sub-questions or knowledge gaps from previous reflection loops.

Spec compliance:
- docs/spec/00_overview.md
- docs/spec/01_use_cases.md (UC-05)
- docs/plan.md (W4-1, W4-2)
- Rule 2: LLM/Tool execution only; interrupt() is in source_curation node.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

from app.config import settings
from app.graph.state import DeepResearchState
from app.models.schemas import AuthorInfo, SourceMetadata
from app.tools.search_papers import ScholarRateLimitError
from app.tools.search_papers import search_papers as default_search_papers
from app.tools.search_web import search_web as default_search_web

logger = logging.getLogger(__name__)


def _classify_tier(url: str | None, source_type: str) -> int:
    """
    Tier 1: Academic peer-reviewed (.edu, .gov, arxiv, ieee, acm, springer, etc.)
    Tier 2: Official vendor documentation, Github, Cloud docs
    Tier 3: General web blogs and forums
    """
    if source_type == "paper":
        return 1

    if not url:
        return 2

    url_lower = url.lower()
    tier_1_domains = [
        ".edu", ".gov", "arxiv.org", "ieee.org", "acm.org",
        "semanticscholar.org", "nature.com", "springer.com",
        "sciencedirect.com", "biorxiv.org", "openreview.net",
    ]
    tier_2_domains = [
        "github.com", "docs.", "cloud.google.com", "aws.amazon.com",
        "huggingface.co", "openai.com", "anthropic.com", "langchain.com",
        "microsoft.com", "deepmind.google",
    ]

    for d in tier_1_domains:
        if d in url_lower:
            return 1
    for d in tier_2_domains:
        if d in url_lower:
            return 2
    return 3


async def searcher_node(
    state: DeepResearchState,
    *,
    search_papers_fn: Callable[..., Any] | None = None,
    search_web_fn: Callable[..., Any] | None = None,
    enable_academic_web_fallback: bool | None = None,
) -> dict[str, Any]:
    """
    Executes search queries and collects candidate sources.
    Receives search functions as injectable dependencies for testing.
    """
    if state.get("status") in ("FAILED", "CANCELLED"):
        return {}

    logger.info("🔍 Searcher: Starting multi-source retrieval...")

    loop_count = state.get("loop_count", 0)
    is_targeted = bool(state.get("targeted_re_search_active", False))
    targeted_source_cap = 3
    existing_sources = list(state.get("sources") or state.get("sources_found") or [])
    existing_urls = {s.url for s in existing_sources if s.url}
    existing_dois = {s.doi for s in existing_sources if s.doi}

    paper_searcher = search_papers_fn or default_search_papers
    web_searcher = search_web_fn or default_search_web

    # Determine queries to execute
    if is_targeted:
        queries = [
            (gap.suggested_query, gap.target_source, f"targeted_gap_{i}")
            for i, gap in enumerate(list(state.get("knowledge_gaps", []))[:2])
            if gap.suggested_query.strip()
        ]
    elif loop_count == 0:
        queries = [
            (sq.question, sq.target_source, sq.id)
            for sq in state.get("research_plan", [])
        ]
    else:
        queries = [
            (gap.suggested_query, gap.target_source, f"gap_{i}")
            for i, gap in enumerate(state.get("knowledge_gaps", []))
        ]

    new_sources: list[SourceMetadata] = []
    errors: list[str] = []
    ref_counter = sum(
        1 for s in existing_sources if not s.source_id.startswith(("REF_URL_", "REF_PDF_"))
    )

    # Seed user-supplied priority URLs as HITL 2 candidates on the first loop (not targeted re-search)
    if loop_count == 0 and not is_targeted:
        priority_urls = list(state.get("priority_urls") or [])
        url_counter = sum(1 for s in existing_sources if s.source_id.startswith("REF_URL_"))
        for raw_url in priority_urls:
            cleaned_url = raw_url.strip()
            if not cleaned_url or cleaned_url in existing_urls:
                continue
            parsed = urlparse(cleaned_url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                errors.append(f"Skipped invalid priority URL: {cleaned_url}")
                continue
            url_counter += 1
            tier = _classify_tier(cleaned_url, "webpage")
            new_sources.append(
                SourceMetadata(
                    source_id=f"REF_URL_{url_counter}",
                    url=cleaned_url,
                    title=parsed.netloc + (parsed.path if parsed.path not in ("", "/") else ""),
                    authors=[],
                    author_details=[],
                    year=None,
                    doi=None,
                    source_type="webpage",
                    content_snippet="URL ưu tiên do người dùng cung cấp.",
                    tier=tier,
                    credibility_tier=tier,
                    citation_count=None,
                    approved=True,
                )
            )
            existing_urls.add(cleaned_url)

    scholar_calls = 0
    tavily_calls = 0
    fallback_calls = 0
    allow_academic_fallback = (
        enable_academic_web_fallback
        if enable_academic_web_fallback is not None
        else (search_papers_fn is None)
    )

    def _append_web_results(web_results: list[Any]) -> int:
        nonlocal ref_counter
        added = 0
        for wr in web_results:
            if is_targeted and len(new_sources) >= targeted_source_cap:
                break
            if wr.url and wr.url in existing_urls:
                continue
            ref_counter += 1
            tier = _classify_tier(wr.url, "webpage")
            src = SourceMetadata(
                source_id=f"REF_{ref_counter}",
                url=wr.url,
                title=wr.title,
                authors=[],
                author_details=[],
                year=None,
                doi=None,
                source_type="webpage",
                content_snippet=wr.content_snippet,
                tier=tier,
                credibility_tier=tier,
                citation_count=None,
                approved=True,
            )
            new_sources.append(src)
            if wr.url:
                existing_urls.add(wr.url)
            added += 1
        return added

    for query_text, target_source, _qid in queries:
        if is_targeted and len(new_sources) >= targeted_source_cap:
            break
        try:
            if target_source == "academic":
                if scholar_calls >= settings.max_scholar_calls:
                    logger.info("Soft cap reached for Semantic Scholar calls; skipping further calls")
                    continue

                scholar_calls += 1
                year_range = state.get("year_range")
                year_from, year_to = year_range if year_range else (None, None)
                academic_results: list[Any] = []
                need_web_fallback = False

                try:
                    academic_results = await paper_searcher(
                        query=query_text,
                        max_results=5,
                        year_from=year_from,
                        year_to=year_to,
                    )
                    if not academic_results:
                        need_web_fallback = True
                except ScholarRateLimitError as rate_exc:
                    err_msg = f"Search query '{query_text}' hit Semantic Scholar 429: {rate_exc}"
                    logger.warning("⚠️ %s", err_msg)
                    errors.append(err_msg)
                    need_web_fallback = True

                for r in academic_results:
                    if is_targeted and len(new_sources) >= targeted_source_cap:
                        break
                    if (r.url and r.url in existing_urls) or (r.doi and r.doi in existing_dois):
                        continue

                    ref_counter += 1
                    src = SourceMetadata(
                        source_id=f"REF_{ref_counter}",
                        url=r.url,
                        title=r.title,
                        authors=r.authors,
                        author_details=r.author_details or [AuthorInfo(name=a) for a in r.authors],
                        year=r.year,
                        doi=r.doi,
                        source_type="paper",
                        content_snippet=r.abstract,
                        tier=1,
                        credibility_tier=1,
                        citation_count=r.citation_count,
                        approved=True,
                    )
                    new_sources.append(src)
                    if r.url:
                        existing_urls.add(r.url)
                    if r.doi:
                        existing_dois.add(r.doi)

                # Graceful Tavily academic fallback when Semantic Scholar returns 429 or 0 results (W6-5)
                if need_web_fallback and allow_academic_fallback and fallback_calls < 2:
                    fallback_calls += 1
                    fb_query = f"{query_text} paper arxiv"
                    fb_results = await web_searcher(query=fb_query, max_results=4)
                    added_fb = _append_web_results(fb_results)
                    logger.info(
                        "🔍 Searcher: Academic fallback via Tavily for '%s' -> %d new result(s)",
                        query_text,
                        added_fb,
                    )
                else:
                    logger.info(
                        "🔍 Searcher: '%s' (academic) -> %d results",
                        query_text,
                        len(academic_results),
                    )

            else:  # "web"
                if tavily_calls >= settings.max_tavily_calls:
                    logger.info("Soft cap reached for Tavily calls; skipping further calls")
                    continue

                tavily_calls += 1
                web_results = await web_searcher(query=query_text, max_results=5)
                _append_web_results(web_results)
                logger.info(
                    "🔍 Searcher: '%s' (web) -> %d results",
                    query_text,
                    len(web_results),
                )

        except Exception as exc:
            err_msg = f"Search query '{query_text}' failed: {str(exc)}"
            logger.error(f"❌ {err_msg}")
            errors.append(err_msg)

    logger.info(f"🔍 Searcher: Discovered {len(new_sources)} new candidates (Total: {len(existing_sources) + len(new_sources)})")

    return {
        "sources": new_sources,
        "sources_found": new_sources,
        "latest_new_source_ids": [s.source_id for s in new_sources],
        "targeted_new_source_ids": [s.source_id for s in new_sources] if is_targeted else [],
        "status": "WAITING_SOURCE_CURATION",
        "errors": errors,
    }
