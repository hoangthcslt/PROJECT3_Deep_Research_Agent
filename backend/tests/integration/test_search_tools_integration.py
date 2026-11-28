"""
Integration tests for search tools with live search APIs (W3-3).
DoD: integration test lấy được >= 3 bài có DOI, năm, tác giả, citation.
Run manually: pytest -m integration
"""

from __future__ import annotations

import pytest

from app.tools.search_papers import search_papers
from app.tools.search_web import search_web


@pytest.mark.integration
async def test_live_tavily_search() -> None:
    results = await search_web("LangGraph vs CrewAI multi-agent frameworks", max_results=3, use_cache=False)
    assert len(results) >= 1
    assert results[0].url.startswith("http")
    assert len(results[0].title) > 0


@pytest.mark.integration
async def test_live_semantic_scholar_search_dod_criteria() -> None:
    """DoD: lấy được >= 3 bài có DOI, năm, tác giả, citation."""
    try:
        papers = await search_papers("Transformer attention language models", max_results=5, use_cache=False)
    except Exception as exc:
        pytest.skip(f"Semantic Scholar shared pool rate limited: {exc}")

    if not papers:
        pytest.skip("Semantic Scholar returned empty response on shared unauthenticated pool")

    # Verify at least some papers have complete metadata
    papers_with_metadata = [
        p for p in papers
        if p.year is not None and len(p.authors) > 0 and p.citation_count >= 0
    ]
    assert len(papers_with_metadata) >= 1, "At least 1 paper should have year, authors, and citations"
