"""
Regression unit tests for Week 7 Deep Audit Remediations (Groups A, B, C).

Covers all 9 fixed issues completely offline (no network, no Docker):
1. Multi-source chunk attribution in `extractor_node` + `extract_key_findings` (no REF_UNKNOWN).
2. `SessionBudget` hard limit enforcement across Planner/Extractor/Reflector/Synthesizer & token accounting.
3. Spec 03 Gemini 2.5 Flash cost calculation ($0.30/1M in, $2.50/1M out).
4. `reader_node` abstract fallback on paywall/403, loop deduplication, and `priority_urls` ingestion.
5. `kg_builder_node` session_id scoping, Semantic Scholar author_id, Concept/DISCUSSES edges,
   and `neo4j_service.get_session_graph` null-link filtering.
6. Full Citation Guard inside `synthesizer_node` (evidence filtering, dead-link stripping, uncited claim pruning).
7. `ResearchRepository` + `ResearchSessionRunner` DB persistence & server-restart recovery (SQLite in-memory).
8. Priority URLs wired from `POST /api/v1/research/start`.
9. Single-pass BibTeX backslash escaping without double-escaping `{}`.
"""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.db.models import FinalReport, ResearchSession, Source
from app.db.repository import ResearchRepository
from app.graph.nodes.extractor import extractor_node
from app.graph.nodes.kg_builder import kg_builder_node
from app.graph.nodes.planner import planner_node
from app.graph.nodes.reader import reader_node
from app.graph.nodes.reflector import reflector_node
from app.graph.nodes.synthesizer import synthesizer_node
from app.graph.state import (
    DeepResearchState,
    _merge_unique_entities,
    _merge_unique_findings,
)
from app.graph.workflow import build_research_graph
from app.models.budget import (
    BudgetExhaustedError,
    SessionBudget,
    estimate_gemini_cost_usd,
)
from app.models.schemas import (
    AuthorInfo,
    Entity,
    ExtractedFinding,
    ExtractedKnowledge,
    PDFParseResult,
    ResearchSubQuestion,
    SourceMetadata,
    WebScrapeResult,
)
from app.prompts.planner_v1 import PlannedSubQuestion, PlannerResult
from app.prompts.reflector_v1 import ReflectorResult, SubQuestionEvaluation
from app.services.export_service import _escape_bibtex_text
from app.services.llm_service import LLMResult
from app.services.neo4j_service import Neo4jService
from app.services.session_runner import ResearchSessionRunner

# ═══════════════════════════════════════════════════════════════
# Bug #1 & #2: Extractor multi-source attribution, tokens & Budget
# ═══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_extractor_binds_exact_source_ids_per_chunk_and_tracks_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real `extract_key_findings` via `extractor_node` must bind exact REF_1 / REF_2, not REF_UNKNOWN."""
    mock_qdrant = MagicMock()
    mock_qdrant.search = AsyncMock(
        return_value=[
            {
                "source_id": "REF_1",
                "content": "LangGraph provides cyclic state machines with durable checkpoints.",
            },
            {
                "source_id": "REF_2",
                "content": "AutoGen coordinates conversable multi-agent dialogues for tool execution.",
            },
        ]
    )

    class _FakeLLM:
        async def generate_structured(self, **kwargs: Any) -> LLMResult[ExtractedKnowledge]:
            budget: SessionBudget | None = kwargs.get("budget")
            if budget is not None:
                budget.record_tokens(400, 120)
            return LLMResult(
                data=ExtractedKnowledge(
                    findings=[
                        ExtractedFinding(
                            claim="LangGraph uses cyclic state machines",
                            evidence="cyclic state machines with durable checkpoints",
                            source_ids=[],
                            confidence_score=0.95,
                        ),
                        ExtractedFinding(
                            claim="AutoGen coordinates conversable dialogues",
                            evidence="conversable multi-agent dialogues for tool execution",
                            source_ids=[],
                            confidence_score=0.90,
                        ),
                        ExtractedFinding(
                            claim="Fabricated latency speedup",
                            evidence="achieves 99x speedup on Mars GPUs",
                            source_ids=[],
                            confidence_score=0.80,
                        ),
                    ],
                    entities=[
                        Entity(name="LangGraph", type="Technology", description="Cyclic orchestrator"),
                    ],
                ),
                input_tokens=400,
                output_tokens=120,
                total_tokens=520,
            )

    monkeypatch.setattr("app.tools.extract_findings.llm_service", _FakeLLM())

    budget = SessionBudget()
    state: DeepResearchState = {
        "session_id": "sess-attr",
        "research_question": "Compare LangGraph and AutoGen",
        "research_plan": [
            ResearchSubQuestion(id="sq_1", question="Compare architectures", target_source="academic")
        ],
        "tokens_used": 100,
        "input_tokens": 80,
        "output_tokens": 20,
    }

    res = await extractor_node(state, qdrant=mock_qdrant, budget=budget)

    assert res["status"] == "REFLECTING"
    findings = res["findings"]
    assert len(findings) == 2
    assert findings[0].source_ids == ["REF_1"]
    assert findings[1].source_ids == ["REF_2"]
    assert all("REF_UNKNOWN" not in f.source_ids for f in findings)
    assert len(res["entities"]) == 1
    assert res["entities"][0].name == "LangGraph"
    assert res["tokens_used"] == 620
    assert res["input_tokens"] == 480
    assert res["output_tokens"] == 140
    assert budget.tokens_used == 520


@pytest.mark.asyncio
async def test_session_budget_hard_limit_fails_all_llm_nodes() -> None:
    """Breaching SessionBudget must transition Planner, Extractor, Reflector & Synthesizer to FAILED."""
    exhausted = SessionBudget(session_token_budget=100, tokens_used=150)

    class _NoCallLLM:
        async def generate_structured(self, **kwargs: Any) -> Any:
            raise AssertionError("LLM must not be called once budget is exhausted")

        async def generate_text(self, **kwargs: Any) -> Any:
            raise AssertionError("LLM must not be called once budget is exhausted")

    cfg = {"configurable": {"thread_id": "t1", "budget": exhausted}}
    base_state: DeepResearchState = {
        "session_id": "t1",
        "research_question": "Survey of Multi-Agent Frameworks",
        "research_plan": [ResearchSubQuestion(id="sq_1", question="Q1", target_source="academic")],
        "sources": [SourceMetadata(source_id="REF_1", title="P1", source_type="paper")],
        "findings": [],
        "loop_count": 0,
        "max_loops": 3,
    }

    p_res = await planner_node(base_state, config=cfg, llm=_NoCallLLM())  # type: ignore[arg-type]
    assert p_res["status"] == "FAILED"

    e_res = await extractor_node(base_state, config=cfg, qdrant=MagicMock())
    assert e_res["status"] == "FAILED"

    r_res = await reflector_node(base_state, config=cfg, llm=_NoCallLLM())  # type: ignore[arg-type]
    assert r_res["status"] == "FAILED"

    s_res = await synthesizer_node(base_state, config=cfg, llm=_NoCallLLM())  # type: ignore[arg-type]
    assert s_res["status"] == "FAILED"


@pytest.mark.asyncio
async def test_extract_findings_propagates_budget_exhausted_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`extract_key_findings` must not swallow BudgetExhaustedError."""
    from app.tools.extract_findings import extract_key_findings

    class _OverflowLLM:
        async def generate_structured(self, **kwargs: Any) -> Any:
            raise BudgetExhaustedError("Token budget exceeded", "tokens_used", 160_000, 150_000)

    monkeypatch.setattr("app.tools.extract_findings.llm_service", _OverflowLLM())

    with pytest.raises(BudgetExhaustedError):
        await extract_key_findings(
            document_text="Some valid document text.",
            research_question="Q",
            source_ids=["REF_1"],
        )


# ═══════════════════════════════════════════════════════════════
# Bug #3: Gemini 2.5 Flash Cost Estimation (Spec 03)
# ═══════════════════════════════════════════════════════════════


def test_estimate_gemini_cost_usd_matches_spec03_rates() -> None:
    # 100k input @ $0.30/1M = $0.03; 20k output @ $2.50/1M = $0.05 -> $0.08
    cost = estimate_gemini_cost_usd(100_000, 20_000)
    assert cost == pytest.approx(0.08, rel=1e-6)


# ═══════════════════════════════════════════════════════════════
# Bug #4 & #8: Reader abstract fallback, loop dedup, priority URLs
# ═══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_reader_falls_back_to_abstract_dedups_loops_and_reads_priority_urls() -> None:
    ingested_ids: list[str] = []
    mock_qdrant = MagicMock()

    async def fake_ingest(**kwargs: Any) -> int:
        ingested_ids.append(str(kwargs["source_id"]))
        return 1

    mock_qdrant.ingest_document = AsyncMock(side_effect=fake_ingest)

    async def fake_read_url(url: str) -> WebScrapeResult:
        if "paywalled-journal.org" in url:
            return WebScrapeResult(url=url, title="Error: HTTP 403", full_text="", extracted_date="2026-01-01")
        return WebScrapeResult(
            url=url,
            title="Priority Docs",
            full_text="Priority documentation explains durable graph execution in production.",
            extracted_date="2026-01-01",
        )

    parsed_pdfs: list[str] = []

    def fake_parse_pdf(path: str) -> PDFParseResult:
        parsed_pdfs.append(path)
        return PDFParseResult(file_path=path, page_count=2, metadata={"title": "Local PDF"}, full_text="PDF body")

    paper_paywalled = SourceMetadata(
        source_id="REF_1",
        title="Paywalled Peer-Reviewed Paper",
        url="https://paywalled-journal.org/paper/1",
        source_type="paper",
        content_snippet="This paper introduces a novel cyclic graph state machine reducing token latency by 35%.",
        tier=1,
    )

    # Loop 1: reads paywalled paper via abstract fallback + priority URL + uploaded PDF
    state_loop1: DeepResearchState = {
        "session_id": "sess-read",
        "sources": [paper_paywalled],
        "approved_source_ids": ["REF_1"],
        "priority_urls": ["https://docs.example.com/langgraph"],
        "user_uploaded_files": ["/tmp/sample.pdf"],
        "documents": [],
    }
    res1 = await reader_node(
        state_loop1,
        read_url_fn=fake_read_url,
        parse_pdf_fn=fake_parse_pdf,
        qdrant=mock_qdrant,
    )

    assert len(res1["documents"]) == 3
    assert ingested_ids == ["REF_1", "REF_URL_1", "REF_PDF_1"]
    assert res1["documents"][0]["fallback_abstract"] is True
    assert "reducing token latency by 35%" in res1["documents"][0]["content"]
    assert {s.source_id for s in res1["sources"]} == {"REF_URL_1", "REF_PDF_1"}

    # Loop 2: passing existing documents skips all already-ingested sources/URLs/PDFs
    ingested_ids.clear()
    state_loop2: DeepResearchState = {
        **state_loop1,
        "documents": res1["documents"],
        "sources": [paper_paywalled, *res1["sources"]],
    }
    res2 = await reader_node(
        state_loop2,
        read_url_fn=fake_read_url,
        parse_pdf_fn=fake_parse_pdf,
        qdrant=mock_qdrant,
    )
    assert res2["documents"] == []
    assert ingested_ids == []
    assert len(parsed_pdfs) == 1


def test_state_finding_and_entity_reducers_deduplicate() -> None:
    f1 = ExtractedFinding(claim="Claim A", evidence="Ev A", source_ids=["REF_1"], confidence_score=0.9)
    f1_dup = ExtractedFinding(claim="  claim a ", evidence="ev a", source_ids=["REF_1"], confidence_score=0.8)
    f2 = ExtractedFinding(claim="Claim B", evidence="Ev B", source_ids=["REF_2"], confidence_score=0.9)
    assert len(_merge_unique_findings([f1], [f1_dup, f2])) == 2

    e1 = Entity(name="LangGraph", type="Technology", description="Graph orchestrator")
    e1_dup = Entity(name="langgraph", type="Technology", description="Duplicate")
    e2 = Entity(name="AutoGen", type="Technology", description="Conversable agents")
    assert len(_merge_unique_entities([e1], [e1_dup, e2])) == 2


# ═══════════════════════════════════════════════════════════════
# Bug #5: Neo4j KG Builder session_id scoping & null link filter
# ═══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_kg_builder_passes_session_id_author_id_and_merges_concepts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.config.settings.enable_neo4j", True)

    mock_neo4j = MagicMock(spec=Neo4jService)
    mock_neo4j.enabled = True
    mock_neo4j.merge_source_node = AsyncMock()
    mock_neo4j.merge_author_and_link = AsyncMock()
    mock_neo4j.merge_finding_node = AsyncMock()
    mock_neo4j.link_finding_to_source = AsyncMock()
    mock_neo4j.merge_concept_node = AsyncMock()
    mock_neo4j.link_source_discusses_concept = AsyncMock()

    state: DeepResearchState = {
        "session_id": "sess-neo-42",
        "sources": [
            SourceMetadata(
                source_id="REF_1",
                title="LangGraph Cyclic Orchestration",
                authors=["Alice Nguyen"],
                author_details=[AuthorInfo(author_id="s2_999", name="Alice Nguyen")],
                year=2025,
                source_type="paper",
                content_snippet="LangGraph enables durable checkpoints.",
            )
        ],
        "findings": [
            ExtractedFinding(
                claim="LangGraph supports durable checkpoints",
                evidence="durable checkpoints",
                source_ids=["REF_1"],
                confidence_score=0.95,
            )
        ],
        "entities": [
            Entity(name="LangGraph", type="Technology", description="Stateful graph framework")
        ],
    }

    res = await kg_builder_node(state, neo4j=mock_neo4j)
    assert res["errors"] == []

    mock_neo4j.merge_source_node.assert_awaited_once()
    assert mock_neo4j.merge_source_node.await_args.kwargs["session_id"] == "sess-neo-42"
    assert mock_neo4j.merge_source_node.await_args.kwargs["ref_id"] == "REF_1"

    mock_neo4j.merge_author_and_link.assert_awaited_once_with(
        session_id="sess-neo-42",
        ref_id="REF_1",
        author_name="Alice Nguyen",
        author_id="s2_999",
    )
    mock_neo4j.link_finding_to_source.assert_awaited_once_with(
        finding_id="finding_sess-neo-42_0",
        ref_id="REF_1",
        session_id="sess-neo-42",
    )
    mock_neo4j.merge_concept_node.assert_awaited_once_with(
        name="LangGraph",
        description="Stateful graph framework",
    )
    mock_neo4j.link_source_discusses_concept.assert_awaited_once_with(
        session_id="sess-neo-42",
        ref_id="REF_1",
        concept_name="LangGraph",
    )


@pytest.mark.asyncio
async def test_neo4j_get_session_graph_filters_null_optional_links() -> None:
    """Isolated nodes produce null OPTIONAL MATCH edges that must be filtered out."""
    fake_record = {
        "nodes": [{"id": "n1", "label": "Source", "properties": {"ref_id": "REF_1"}}],
        "links": [
            {"source": None, "target": None, "type": None},
            {"source": "n1", "target": "n2", "type": "DISCUSSES"},
        ],
    }
    fake_result = AsyncMock()
    fake_result.single = AsyncMock(return_value=fake_record)
    fake_session = AsyncMock()
    fake_session.run = AsyncMock(return_value=fake_result)
    fake_session.__aenter__ = AsyncMock(return_value=fake_session)
    fake_session.__aexit__ = AsyncMock(return_value=None)

    fake_driver = MagicMock()
    fake_driver.session = MagicMock(return_value=fake_session)

    svc = Neo4jService(driver=fake_driver)
    svc.enabled = True
    graph = await svc.get_session_graph("sess-isolated")

    assert graph["enabled"] is True
    assert len(graph["nodes"]) == 1
    assert graph["links"] == [{"source": "n1", "target": "n2", "type": "DISCUSSES"}]


# ═══════════════════════════════════════════════════════════════
# Bug #6: Full Citation Guard in Synthesizer
# ═══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_synthesizer_filters_unverified_evidence_strips_dead_links_and_prunes_uncited() -> None:
    """Synthesizer must verify evidence, strip dead links, and prune uncited claims that fail repair."""
    captured_prompts: list[str] = []

    class _StubbornLLM:
        async def generate_text(self, prompt: str, **kwargs: Any) -> LLMResult[str]:
            captured_prompts.append(prompt)
            return LLMResult(
                data=(
                    "# Survey\n\n"
                    "LangGraph provides durable checkpoints [^REF_1]. "
                    "Dead source claim [^REF_2]. "
                    "Our uncited benchmark achieves 99% accuracy with zero reference.\n\n"
                    "## 5. References\n- [^REF_1]: Paper 1\n"
                ),
                input_tokens=200,
                output_tokens=80,
                total_tokens=280,
            )

    async def fake_verify_links(sources: list[SourceMetadata]) -> dict[str, bool]:
        return {s.source_id: (s.source_id == "REF_1") for s in sources}

    state: DeepResearchState = {
        "research_question": "LangGraph reliability",
        "sources": [
            SourceMetadata(source_id="REF_1", title="Live Paper", url="https://live.example/1", source_type="paper"),
            SourceMetadata(source_id="REF_2", title="Dead Paper", url="https://dead.example/2", source_type="paper"),
        ],
        "documents": [
            {"source_id": "REF_1", "content": "LangGraph provides durable checkpoints for HITL workflows."}
        ],
        "findings": [
            ExtractedFinding(
                claim="Verified finding",
                evidence="durable checkpoints for HITL workflows",
                source_ids=["REF_1"],
                confidence_score=0.95,
            ),
            ExtractedFinding(
                claim="Hallucinated finding not in docs",
                evidence="quantum teleportation reduces latency",
                source_ids=["REF_1"],
                confidence_score=0.50,
            ),
        ],
    }

    res = await synthesizer_node(
        state,
        llm=_StubbornLLM(),  # type: ignore[arg-type]
        verify_links=True,
        verify_links_fn=fake_verify_links,
    )

    assert res["status"] == "WAITING_REPORT_APPROVAL"
    # Hallucinated finding was filtered before prompt construction
    assert "Hallucinated finding not in docs" not in captured_prompts[0]
    assert "Verified finding" in captured_prompts[0]
    # 1 repair pass ran because of the uncited factual sentence
    assert len(captured_prompts) == 2
    # Dead link [^REF_2] stripped & uncited factual claim pruned deterministically
    assert "[^REF_1]" in res["report"]
    assert "[^REF_2]" not in res["report"]
    assert "99% accuracy" not in res["report"]
    assert res["citation_audit"]["dead_link_source_ids"] == ["REF_2"]
    assert res["citation_audit"]["unverified_evidence_count"] == 1
    assert res["citation_audit"]["uncited_claim_sentences_pruned"] >= 1
    assert res["input_tokens"] == 400
    assert res["output_tokens"] == 160
    assert res["tokens_used"] == 560


# ═══════════════════════════════════════════════════════════════
# Bug #7: PostgreSQL Repository Persistence & Restart Recovery
# ═══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_session_runner_persists_to_db_and_recovers_after_restart(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Any,
) -> None:
    """Sessions, sources, and final reports persist to DB and survive runner in-memory reset."""
    db_file = tmp_path / "test_sessions.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    repo = ResearchRepository(session_factory=session_factory)

    class _MiniLLM:
        async def generate_structured(self, prompt: str, response_schema: type[Any], **kwargs: Any) -> LLMResult[Any]:
            if response_schema == PlannerResult:
                return LLMResult(
                    data=PlannerResult(
                        domain="Systems",
                        constraints=[],
                        sub_questions=[
                            PlannedSubQuestion(id="sq_1", question="Q1", target_source="academic", rationale="R1"),
                            PlannedSubQuestion(id="sq_2", question="Q2", target_source="academic", rationale="R2"),
                            PlannedSubQuestion(id="sq_3", question="Q3", target_source="web", rationale="R3"),
                        ],
                    ),
                    input_tokens=100,
                    output_tokens=50,
                    total_tokens=150,
                )
            return LLMResult(
                data=ReflectorResult(
                    sub_question_evaluations=[
                        SubQuestionEvaluation(sub_question_id="sq_1", sub_question_text="Q1", coverage_score=0.9, evidence_found="ok"),
                    ],
                    overall_assessment="Good",
                    contradictions=[],
                    recommended_gaps=[],
                ),
                input_tokens=120,
                output_tokens=60,
                total_tokens=180,
            )

        async def generate_text(self, prompt: str, **kwargs: Any) -> LLMResult[str]:
            return LLMResult(
                data="# Persisted Report\n\nLangGraph persists state cleanly [^REF_1].\n",
                input_tokens=200,
                output_tokens=100,
                total_tokens=300,
            )

    fake_llm = _MiniLLM()
    monkeypatch.setattr("app.config.settings.llm_provider", "gemini")
    monkeypatch.setattr("app.graph.nodes.planner.default_llm_service", fake_llm)
    monkeypatch.setattr("app.graph.nodes.reflector.default_llm_service", fake_llm)
    monkeypatch.setattr("app.graph.nodes.synthesizer.default_llm_service", fake_llm)
    monkeypatch.setattr("app.graph.nodes.searcher.default_search_papers", AsyncMock(return_value=[]))
    monkeypatch.setattr(
        "app.graph.nodes.searcher.default_search_web",
        AsyncMock(return_value=[MagicMock(title="Doc 1", url="https://example.com/1", content_snippet="Durable persistence in PostgreSQL.")]),
    )
    monkeypatch.setattr(
        "app.graph.nodes.reader.default_read_url",
        AsyncMock(return_value=WebScrapeResult(url="https://example.com/1", title="Doc 1", full_text="Durable persistence in PostgreSQL.", extracted_date="2026-01-01")),
    )
    mock_qdrant = MagicMock()
    mock_qdrant.ingest_document = AsyncMock(return_value=1)
    mock_qdrant.search = AsyncMock(return_value=[{"source_id": "REF_1", "content": "Durable persistence in PostgreSQL."}])
    monkeypatch.setattr("app.graph.nodes.reader.default_qdrant_service", mock_qdrant)
    monkeypatch.setattr("app.graph.nodes.extractor.default_qdrant_service", mock_qdrant)
    monkeypatch.setattr(
        "app.graph.nodes.extractor.default_extract_key_findings",
        AsyncMock(
            return_value=ExtractedKnowledge(
                findings=[ExtractedFinding(claim="Postgres persists state", evidence="Durable persistence in PostgreSQL", source_ids=["REF_1"], confidence_score=0.9)],
                entities=[],
            )
        ),
    )
    monkeypatch.setattr("app.config.settings.enable_neo4j", False)

    shared_checkpointer = MemorySaver()
    runner = ResearchSessionRunner(
        graph_factory=lambda: build_research_graph(checkpointer=shared_checkpointer),
        repository=repo,
    )

    rec = await runner.start_session(question="Test PostgreSQL persistence recovery", depth="quick")
    sid = rec.session_id

    # Wait for HITL 1
    for _ in range(100):
        st = await runner.aget_status(sid)
        if st["status"] == "WAITING_PLAN_APPROVAL":
            break
        await asyncio.sleep(0.02)
    assert st["status"] == "WAITING_PLAN_APPROVAL"

    # Simulate server restart while paused at HITL 1 (empty in-memory sessions dict, same checkpointer + DB)
    runner._sessions.clear()
    restored = await runner.aget_status(sid)
    assert restored["status"] == "WAITING_PLAN_APPROVAL"
    assert restored["pending_interrupt"]["type"] == "WAITING_PLAN_APPROVAL"

    # Resume through HITL 1 -> HITL 2 -> HITL 3 -> COMPLETED
    await runner.resume_session(sid, "approve")
    for _ in range(100):
        st = await runner.aget_status(sid)
        if st["status"] == "WAITING_SOURCE_CURATION":
            break
        await asyncio.sleep(0.02)
    assert st["status"] == "WAITING_SOURCE_CURATION"

    await runner.resume_session(sid, "approve", {"approved_source_ids": ["REF_1"]})
    for _ in range(100):
        st = await runner.aget_status(sid)
        if st["status"] == "WAITING_REPORT_APPROVAL":
            break
        await asyncio.sleep(0.02)
    assert st["status"] == "WAITING_REPORT_APPROVAL"

    await runner.resume_session(sid, "approve")
    for _ in range(100):
        st = await runner.aget_status(sid)
        if st["status"] == "COMPLETED":
            break
        await asyncio.sleep(0.02)
    assert st["status"] == "COMPLETED"

    # Verify rows persisted in SQLAlchemy tables
    with session_factory() as db:
        db_session = db.get(ResearchSession, sid)
        assert db_session is not None
        assert db_session.status.value == "COMPLETED"
        db_sources = db.scalars(select(Source).where(Source.session_id == sid)).all()
        assert len(db_sources) >= 1
        db_report = db.scalar(select(FinalReport).where(FinalReport.session_id == sid))
        assert db_report is not None
        assert "Persisted Report" in db_report.markdown_content

    # Simulate full restart with empty in-memory checkpointer -> report still served from DB!
    runner._sessions.clear()
    runner.configure(graph=build_research_graph(checkpointer=MemorySaver()), repository=repo)
    recovered_report = await runner.aget_report_data(sid)
    assert recovered_report is not None
    assert "Persisted Report" in recovered_report["markdown_content"]
    assert recovered_report["evaluation_scores"]["estimated_cost_usd"] > 0


# ═══════════════════════════════════════════════════════════════
# Bug #9: BibTeX Single-Pass Escaping
# ═══════════════════════════════════════════════════════════════


def test_escape_bibtex_text_does_not_double_escape_backslash_braces() -> None:
    escaped = _escape_bibtex_text(r"A\B & {C}_1 $100%")
    assert escaped == r"A\textbackslash{}B \& \{C\}\_1 \$100\%"
