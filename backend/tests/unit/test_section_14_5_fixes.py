"""
Offline unit tests for the 4 bugs fixed from redesign audit Section 14.5:
1. reader_node prioritizes newly discovered sources on follow-up loops.
2. Dead-link citation stripping prunes now-uncited sentences and updates citation_audit.is_valid.
3. .bib export outputs only sources actually cited in the report body (Sections 1-4).
4. Neo4j get_node_detail & GET /api/v1/graph/node/{node_id} enforce session_id scoping.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from app.graph.nodes.reader import reader_node
from app.graph.nodes.searcher import searcher_node
from app.graph.nodes.synthesizer import synthesizer_node
from app.graph.state import DeepResearchState
from app.guardrails.citation_guard import strip_dead_link_citations_with_stats
from app.main import app
from app.models.schemas import (
    ExtractedFinding,
    PaperSearchResult,
    ResearchSubQuestion,
    SourceMetadata,
    WebScrapeResult,
)
from app.services.export_service import filter_citations_by_markdown, generate_bibtex
from app.services.llm_service import LLMResult
from app.services.neo4j_service import Neo4jService
from app.services.session_runner import session_runner


@pytest.mark.asyncio
async def test_reader_prioritizes_newly_discovered_sources_on_followup_loops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.config.settings.max_documents_to_read", 4)

    all_sources = [
        SourceMetadata(
            source_id=f"REF_{i}",
            title=f"Source {i}",
            url=f"https://example.com/{i}",
            source_type="paper",
            tier=1,
        )
        for i in range(1, 9)
    ]
    ingested_ids: list[str] = []

    async def fake_read_url(url: str) -> WebScrapeResult:
        return WebScrapeResult(url=url, title=url, full_text=f"Full text for {url}", extracted_date="2026-01-01")

    mock_qdrant = MagicMock()

    async def fake_ingest(**kwargs: Any) -> int:
        ingested_ids.append(str(kwargs["source_id"]))
        return 1

    mock_qdrant.ingest_document = AsyncMock(side_effect=fake_ingest)

    # Loop 1 reads REF_1..REF_4 (first 4 sources)
    state_loop1: DeepResearchState = {
        "session_id": "sess-loop-order",
        "sources": all_sources[:6],
        "approved_source_ids": [s.source_id for s in all_sources[:6]],
        "documents": [],
    }
    res1 = await reader_node(state_loop1, read_url_fn=fake_read_url, qdrant=mock_qdrant)
    assert ingested_ids == ["REF_1", "REF_2", "REF_3", "REF_4"]

    # Loop 2 adds REF_7 & REF_8 via latest_new_source_ids -> must be read BEFORE backlog REF_5 & REF_6
    ingested_ids.clear()
    state_loop2: DeepResearchState = {
        "session_id": "sess-loop-order",
        "sources": all_sources,
        "approved_source_ids": [s.source_id for s in all_sources],
        "latest_new_source_ids": ["REF_7", "REF_8"],
        "documents": res1["documents"],
    }
    res2 = await reader_node(state_loop2, read_url_fn=fake_read_url, qdrant=mock_qdrant)
    assert ingested_ids == ["REF_7", "REF_8", "REF_5", "REF_6"]
    assert res2["latest_new_source_ids"] == []


@pytest.mark.asyncio
async def test_searcher_emits_latest_new_source_ids() -> None:
    async def fake_papers(query: str, **kwargs: Any) -> list[PaperSearchResult]:
        return [
            PaperSearchResult(
                paper_id="p_new",
                title="Follow-up Paper",
                url="https://arxiv.org/abs/2501.99999",
                authors=["Alice"],
                year=2025,
                citation_count=5,
            )
        ]

    state: DeepResearchState = {
        "session_id": "sess-s",
        "sources": [
            SourceMetadata(
                source_id="REF_1",
                title="Old Paper",
                url="https://arxiv.org/abs/2401.00001",
                source_type="paper",
            )
        ],
        "research_plan": [
            ResearchSubQuestion(id="sq_1", question="follow up query", target_source="academic")
        ],
    }
    res = await searcher_node(state, search_papers_fn=fake_papers)
    assert res["latest_new_source_ids"] == ["REF_2"]
    assert res["targeted_new_source_ids"] == []


def test_strip_dead_link_prunes_dead_only_sentence_and_keeps_multi_cited_sentence() -> None:
    report = (
        "## 1. Executive Summary\n\n"
        "Live and dead claim [^REF_1][^REF_2]. "
        "Only dead source claim [^REF_2]. "
        "Another dead source claim with 99.5% accuracy [^REF_2].\n\n"
        "| Method | Ref |\n"
        "|---|---|\n"
        "| Model A | [^REF_1] [^REF_2] |\n\n"
        "## 5. References\n"
        "- [^REF_1]: Live\n"
        "- [^REF_2]: Dead\n"
    )
    cleaned, pruned = strip_dead_link_citations_with_stats(report, ["REF_2"])

    assert pruned == 2
    assert "Live and dead claim [^REF_1]." in cleaned
    assert "Only dead source claim" not in cleaned
    assert "99.5% accuracy" not in cleaned
    assert "[^REF_2]" not in cleaned.split("## 5. References")[0]
    # Table geometry preserved
    assert "| Model A | [^REF_1] |" in cleaned


@pytest.mark.asyncio
async def test_synthesizer_marks_audit_invalid_when_dead_link_sentence_pruned() -> None:
    class _DeadLinkLLM:
        async def generate_text(self, prompt: str, **kwargs: Any) -> LLMResult[str]:
            return LLMResult(
                data=(
                    "# Survey\n\n"
                    "## 1. Executive Summary\n"
                    "Live claim grounded in paper [^REF_1]. "
                    "Dead claim relying only on broken link [^REF_2].\n\n"
                    "## 5. References\n"
                    "- [^REF_1]: Live\n"
                    "- [^REF_2]: Dead\n"
                ),
                input_tokens=100,
                output_tokens=50,
                total_tokens=150,
            )

    async def fake_verify_links(sources: list[SourceMetadata]) -> dict[str, bool]:
        return {s.source_id: (s.source_id == "REF_1") for s in sources}

    state: DeepResearchState = {
        "research_question": "Dead link pruning test",
        "sources": [
            SourceMetadata(source_id="REF_1", title="Live Paper", url="https://live.example/1", source_type="paper"),
            SourceMetadata(source_id="REF_2", title="Dead Paper", url="https://dead.example/2", source_type="paper"),
        ],
        "documents": [{"source_id": "REF_1", "content": "Live claim grounded in paper."}],
        "findings": [
            ExtractedFinding(
                claim="Live claim",
                evidence="Live claim grounded in paper",
                source_ids=["REF_1"],
                confidence_score=0.9,
            )
        ],
    }

    res = await synthesizer_node(
        state,
        llm=_DeadLinkLLM(),  # type: ignore[arg-type]
        verify_links=True,
        verify_links_fn=fake_verify_links,
    )

    assert "Live claim grounded in paper [^REF_1]." in res["report"]
    assert "Dead claim relying only on broken link" not in res["report"]
    assert "[^REF_2]" not in res["report"]
    audit = res["citation_audit"]
    assert audit["dead_link_source_ids"] == ["REF_2"]
    assert audit["dead_link_sentences_pruned"] == 1
    assert audit["uncited_claim_sentences_pruned"] == 1
    assert audit["remaining_uncited_claim_sentences"] == 0
    assert audit["is_valid"] is False


def test_filter_citations_by_markdown_keeps_only_body_citations_in_order() -> None:
    citations = [
        {"source_id": "REF_1", "title": "Paper 1", "source_type": "paper"},
        {"source_id": "REF_2", "title": "Orphan in Refs", "source_type": "webpage"},
        {"source_id": "REF_3", "title": "Paper 3", "source_type": "paper"},
        {"source_id": "REF_4", "title": "Rejected Source", "source_type": "webpage"},
    ]
    markdown = (
        "# Report\n\n"
        "## 1. Executive Summary\n"
        "First claim [^REF_3], second claim [^REF_1], repeat [^REF_3].\n\n"
        "## 5. References\n"
        "- [^REF_1]: Paper 1\n"
        "- [^REF_2]: Legacy orphan\n"
        "- [^REF_3]: Paper 3\n"
    )
    filtered = filter_citations_by_markdown(citations, markdown)
    assert [c["source_id"] for c in filtered] == ["REF_3", "REF_1"]

    # Zero citations -> empty comment BibTeX
    empty_bib = generate_bibtex(filter_citations_by_markdown(citations, "## 1. Summary\nNo refs."))
    assert empty_bib.startswith("% No citations available")


@pytest.mark.asyncio
async def test_export_bib_endpoint_excludes_uncited_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_report = {
        "markdown_content": (
            "# Survey\n\n"
            "## 1. Executive Summary\n"
            "Only this source is cited [^REF_2].\n\n"
            "## 5. References\n"
            "- [^REF_2]: Cited Blog\n"
        ),
        "citations": [
            {
                "source_id": "REF_1",
                "title": "Uncited Paper",
                "source_type": "paper",
                "authors": ["A"],
                "year": 2024,
                "doi": "10.1000/uncited",
            },
            {
                "source_id": "REF_2",
                "title": "Cited Blog",
                "source_type": "webpage",
                "url": "https://blog.example/2",
            },
            {
                "source_id": "REF_3",
                "title": "Rejected Paper",
                "source_type": "paper",
            },
        ],
    }
    monkeypatch.setattr(session_runner, "aget_report_data", AsyncMock(return_value=fake_report))

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/v1/research/sess-bib/export?format=bib")
        assert resp.status_code == 200
        assert "@misc{REF_2," in resp.text
        assert "REF_1" not in resp.text
        assert "REF_3" not in resp.text


@pytest.mark.asyncio
async def test_neo4j_get_node_detail_scopes_by_session_id_and_route_requires_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}
    fake_result = AsyncMock()
    fake_result.single = AsyncMock(
        return_value={
            "node": {"id": "4:auth:1", "label": "Author", "properties": {"name": "Shared Author"}},
            "neighbors": [
                {
                    "id": "4:src:a",
                    "label": "Source",
                    "relationship": "AUTHORED",
                    "properties": {"session_id": "sess-A", "title": "Paper A"},
                }
            ],
        }
    )

    async def fake_run(query: str, **params: Any) -> Any:
        captured["query"] = query
        captured["params"] = params
        return fake_result

    fake_session = AsyncMock()
    fake_session.run = AsyncMock(side_effect=fake_run)
    fake_session.__aenter__ = AsyncMock(return_value=fake_session)
    fake_session.__aexit__ = AsyncMock(return_value=None)

    fake_driver = MagicMock()
    fake_driver.session = MagicMock(return_value=fake_session)

    svc = Neo4jService(driver=fake_driver)
    svc.enabled = True
    detail = await svc.get_node_detail("4:auth:1", session_id="sess-A")

    assert detail is not None and detail["enabled"] is True
    assert captured["params"] == {"node_id": "4:auth:1", "session_id": "sess-A"}
    assert "n.session_id = $session_id" in captured["query"]
    assert "m.session_id = $session_id" in captured["query"]
    assert "EXISTS { MATCH (m)-[]-(s2) WHERE s2.session_id = $session_id }" in captured["query"]

    # Route enforcement when Neo4j is enabled
    from app.services.neo4j_service import neo4j_service

    monkeypatch.setattr("app.config.settings.enable_neo4j", True)
    monkeypatch.setattr(neo4j_service, "enabled", True)
    mock_detail = AsyncMock(return_value={"enabled": True, "node": {"id": "4:auth:1"}, "neighbors": []})
    monkeypatch.setattr(neo4j_service, "get_node_detail", mock_detail)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        missing_sid = await client.get("/api/v1/graph/node/4:auth:1")
        assert missing_sid.status_code == 422

        scoped = await client.get("/api/v1/graph/node/4:auth:1?session_id=sess-A")
        assert scoped.status_code == 200
        mock_detail.assert_awaited_once_with("4:auth:1", session_id="sess-A")
