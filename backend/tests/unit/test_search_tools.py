"""
Unit tests for search tools (search_papers, search_web, search cache) (W3-3).
No network used; external APIs are mocked using respx and test doubles.
"""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from app.models.schemas import PaperSearchResult, WebSearchResult
from app.tools.search_papers import search_papers
from app.tools.search_web import search_web


@pytest.fixture(autouse=True)
def isolated_search_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure every test runs against a fresh isolated SQLite cache."""
    db_path = tmp_path / "test_cache.sqlite"
    monkeypatch.setattr("app.tools.cache._CACHE_DB", db_path)


@respx.mock
async def test_search_papers_parses_doi_and_author_ids() -> None:
    mock_payload = {
        "data": [
            {
                "paperId": "p12345",
                "title": "Attention Is All You Need",
                "abstract": "The dominant sequence transduction models...",
                "authors": [
                    {"name": "Ashish Vaswani", "authorId": "1741101"},
                    {"name": "Noam Shazeer", "authorId": "2059424"},
                ],
                "citationCount": 95000,
                "year": 2017,
                "url": "https://www.semanticscholar.org/paper/p12345",
                "externalIds": {"DOI": "10.48550/arXiv.1706.03762"},
                "openAccessPdf": {"url": "https://arxiv.org/pdf/1706.03762.pdf"},
            }
        ]
    }

    route = respx.get("https://api.semanticscholar.org/graph/v1/paper/search").mock(
        return_value=httpx.Response(200, json=mock_payload)
    )

    papers = await search_papers("Attention Is All You Need", max_results=1, use_cache=False)

    assert route.called
    assert len(papers) == 1
    p = papers[0]
    assert isinstance(p, PaperSearchResult)
    assert p.paper_id == "p12345"
    assert p.title == "Attention Is All You Need"
    assert p.doi == "10.48550/arXiv.1706.03762"
    assert p.citation_count == 95000
    assert len(p.authors) == 2
    assert p.authors[0] == "Ashish Vaswani"
    assert p.author_details[0].author_id == "1741101"
    assert p.open_access_pdf == "https://arxiv.org/pdf/1706.03762.pdf"


@respx.mock
async def test_search_papers_uses_sqlite_cache() -> None:
    mock_payload = {
        "data": [
            {
                "paperId": "cache_test_1",
                "title": "Cached Transformer Paper",
                "authors": [{"name": "Author A", "authorId": "111"}],
                "citationCount": 50,
                "year": 2023,
                "url": "https://example.com/cached",
                "externalIds": {"DOI": "10.1234/cached"},
            }
        ]
    }

    route = respx.get("https://api.semanticscholar.org/graph/v1/paper/search").mock(
        return_value=httpx.Response(200, json=mock_payload)
    )

    query = "Unique Cache Test Query 2026"
    # First call: hits mocked API
    first_call = await search_papers(query, max_results=1, use_cache=True)
    assert route.call_count == 1
    assert len(first_call) == 1
    assert first_call[0].paper_id == "cache_test_1"

    # Second call: must hit SQLite cache, route call count stays 1!
    second_call = await search_papers(query, max_results=1, use_cache=True)
    assert route.call_count == 1  # Route was NOT called again
    assert len(second_call) == 1
    assert second_call[0].paper_id == "cache_test_1"


async def test_search_papers_empty_query() -> None:
    assert await search_papers("   ") == []


async def test_search_web_with_fake_client() -> None:
    class _FakeTavilyClient:
        def __init__(self) -> None:
            self.calls = 0

        async def search(self, **kwargs: object) -> dict[str, object]:
            self.calls += 1
            return {
                "results": [
                    {
                        "title": "LangGraph Multi-Agent Architecture",
                        "url": "https://langchain.com/blog/langgraph",
                        "content": "LangGraph enables cyclical agent workflows with human-in-the-loop.",
                        "score": 0.94,
                    }
                ]
            }

    fake_client = _FakeTavilyClient()
    query = "Unique Tavily Query 2026"

    # First call
    results = await search_web(query, max_results=1, use_cache=True, client=fake_client)  # type: ignore
    assert fake_client.calls == 1
    assert len(results) == 1
    assert isinstance(results[0], WebSearchResult)
    assert results[0].title == "LangGraph Multi-Agent Architecture"
    assert results[0].relevance_score == 0.94

    # Second call uses cache -> fake_client.calls stays 1
    cached_results = await search_web(query, max_results=1, use_cache=True, client=fake_client)  # type: ignore
    assert fake_client.calls == 1
    assert len(cached_results) == 1
    assert cached_results[0].title == "LangGraph Multi-Agent Architecture"
