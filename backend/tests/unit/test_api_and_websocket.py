"""
Unit tests for Week 5 Backend APIs (W5-1, W5-2, W5-4, W5-5, W5-7).

All tests run 100% offline without external network or real DB dependencies:
- REST API lifecycle (/start, /resume idempotency, /cancel, /report)
- WebSocket v1 schema, buffering, and replay via last_event_id
- Safe PDF upload validation (real %PDF- magic bytes, MIME, 25MB cap, filename sanitization)
- Export formats (.md, .pdf, .bib with @article and @misc fallback)
- Knowledge Graph endpoints (enabled=false, 503 on Neo4j error, node details)
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver

from app.api.websocket import ws_manager
from app.graph.workflow import build_research_graph
from app.main import app
from app.models.schemas import (
    ExtractedFinding,
    ExtractedKnowledge,
    PaperSearchResult,
    WebScrapeResult,
    WebSearchResult,
)
from app.prompts.planner_v1 import PlannedSubQuestion, PlannerResult
from app.prompts.reflector_v1 import ReflectorResult, SubQuestionEvaluation
from app.services.export_service import generate_bibtex, render_markdown_to_pdf_bytes
from app.services.llm_service import LLMResult
from app.services.session_runner import session_runner
from app.services.upload_service import (
    PDFValidationError,
    sanitize_pdf_filename,
    save_validated_pdf,
    validate_pdf_bytes,
)


class _FakeLLM:
    async def generate_structured(self, prompt, response_schema, **kwargs):
        if response_schema == PlannerResult:
            return LLMResult(
                data=PlannerResult(
                    domain="AI Systems",
                    constraints=["2022-2026"],
                    sub_questions=[
                        PlannedSubQuestion(
                            id="sq_1",
                            question="LangGraph stateful execution architecture",
                            target_source="academic",
                            rationale="Core design",
                        ),
                        PlannedSubQuestion(
                            id="sq_2",
                            question="Multi-agent benchmark comparison",
                            target_source="academic",
                            rationale="Benchmarks",
                        ),
                        PlannedSubQuestion(
                            id="sq_3",
                            question="Production HITL patterns in LangGraph",
                            target_source="web",
                            rationale="Engineering",
                        ),
                    ],
                ),
                total_tokens=120,
            )
        if response_schema == ReflectorResult:
            return LLMResult(
                data=ReflectorResult(
                    sub_question_evaluations=[
                        SubQuestionEvaluation(
                            sub_question_id="sq_1",
                            sub_question_text="Architecture",
                            coverage_score=0.90,
                            evidence_found="Graph execution verified",
                        ),
                        SubQuestionEvaluation(
                            sub_question_id="sq_2",
                            sub_question_text="Benchmarks",
                            coverage_score=0.80,
                            evidence_found="Metrics retrieved",
                        ),
                        SubQuestionEvaluation(
                            sub_question_id="sq_3",
                            sub_question_text="HITL",
                            coverage_score=0.85,
                            evidence_found="Interrupt checkpoints verified",
                        ),
                    ],
                    overall_assessment="Strong coverage across all sub-questions.",
                    contradictions=[],
                    recommended_gaps=[],
                ),
                total_tokens=150,
            )
        raise ValueError(f"Unexpected schema {response_schema}")

    async def generate_text(self, prompt, **kwargs):
        return LLMResult(
            data=(
                "# LangGraph Multi-Agent Survey\n\n"
                "## 1. Executive Summary\n"
                "LangGraph models cyclical stateful agents with durable checkpoints [^REF_1].\n\n"
                "## 2. Background & Theoretical Foundations\n"
                "State machines enable deterministic human-in-the-loop workflows [^REF_1].\n\n"
                "## 3. In-Depth Analysis & Comparison Matrix\n"
                "| Framework | State | Reference |\n"
                "|---|---|---|\n"
                "| LangGraph | Graph | [^REF_1] |\n\n"
                "## 4. Limitations & Open Discussion\n"
                "Requires careful checkpoint management [^REF_2].\n\n"
                "## 5. References\n"
                "- [^REF_1]: Vaswani et al., 2024\n"
                "- [^REF_2]: LangChain Blog\n"
            ),
            total_tokens=300,
        )


@pytest.fixture
def patched_pipeline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Patch LLM, search, Qdrant, Neo4j, and upload root for 100% offline API testing."""
    fake_llm = _FakeLLM()
    monkeypatch.setattr("app.graph.nodes.planner.default_llm_service", fake_llm)
    monkeypatch.setattr("app.graph.nodes.reflector.default_llm_service", fake_llm)
    monkeypatch.setattr("app.graph.nodes.synthesizer.default_llm_service", fake_llm)

    async def fake_papers(query, **kwargs):
        return [
            PaperSearchResult(
                paper_id="p_langgraph",
                title="Stateful Multi-Agent Workflows with Checkpoints",
                url="https://arxiv.org/abs/2401.00001",
                doi="10.48550/arXiv.2401.00001",
                authors=["Alice Nguyen", "Bob Tran"],
                year=2024,
                citation_count=42,
            )
        ]

    async def fake_web(query, **kwargs):
        return [
            WebSearchResult(
                title="LangGraph HITL Production Guide",
                url="https://docs.langchain.com/langgraph/hitl",
                content_snippet="Use separate interrupt nodes for safe resume.",
            )
        ]

    async def fake_read_url(url: str):
        return WebScrapeResult(
            url=url,
            title="Document Title",
            full_text="LangGraph models cyclical stateful agents with durable checkpoints.",
            extracted_date="2026-01-01",
        )

    mock_qdrant = MagicMock()
    mock_qdrant.ingest_document = AsyncMock(return_value=1)
    mock_qdrant.search = AsyncMock(
        return_value=[
            {
                "source_id": "REF_1",
                "content": "LangGraph models cyclical stateful agents with durable checkpoints.",
            }
        ]
    )

    async def fake_extract(**kwargs):
        return ExtractedKnowledge(
            findings=[
                ExtractedFinding(
                    claim="LangGraph supports durable HITL checkpoints",
                    evidence="durable checkpoints",
                    source_ids=["REF_1"],
                    confidence_score=0.95,
                )
            ],
            entities=[],
        )

    monkeypatch.setattr("app.graph.nodes.searcher.default_search_papers", fake_papers)
    monkeypatch.setattr("app.graph.nodes.searcher.default_search_web", fake_web)
    monkeypatch.setattr("app.graph.nodes.reader.default_read_url", fake_read_url)
    monkeypatch.setattr("app.graph.nodes.reader.default_qdrant_service", mock_qdrant)
    monkeypatch.setattr("app.graph.nodes.extractor.default_qdrant_service", mock_qdrant)
    monkeypatch.setattr("app.graph.nodes.extractor.default_extract_key_findings", fake_extract)
    monkeypatch.setattr("app.config.settings.enable_neo4j", False)
    monkeypatch.setattr("app.services.upload_service.DEFAULT_UPLOAD_ROOT", tmp_path / "uploads")

    session_runner.reset_for_tests(graph=build_research_graph(checkpointer=MemorySaver()))
    yield
    session_runner.reset_for_tests(graph=None)


async def _wait_for_status(client: httpx.AsyncClient, session_id: str, expected: str) -> dict:
    for _ in range(100):
        resp = await client.get(f"/api/v1/research/{session_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] == expected:
            return data
        await asyncio.sleep(0.02)
    raise AssertionError(f"Timed out waiting for status {expected}; last={data}")


# ═══════════════════════════════════════════════════════════════
# W5-1: REST API Lifecycle, Validation, Idempotency & Cancel
# ═══════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_api_full_hitl_lifecycle_and_exports(patched_pipeline) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Start session
        start_resp = await client.post(
            "/api/v1/research/start",
            json={"question": "Compare LangGraph and CrewAI for stateful agents", "depth": "standard"},
        )
        assert start_resp.status_code == 200
        sid = start_resp.json()["session_id"]

        # 2. Wait for HITL 1 (Plan Approval)
        s1 = await _wait_for_status(client, sid, "WAITING_PLAN_APPROVAL")
        assert s1["pending_interrupt"]["type"] == "WAITING_PLAN_APPROVAL"

        # Invalid modify (< 3 sub-questions) -> 422
        bad_mod = await client.post(
            f"/api/v1/research/{sid}/resume",
            json={"action": "modify", "plan": [{"id": "sq_1", "question": "Only one"}]},
        )
        assert bad_mod.status_code == 422

        # Approve HITL 1
        r1 = await client.post(f"/api/v1/research/{sid}/resume", json={"action": "approve"})
        assert r1.status_code == 200

        # 3. Wait for HITL 2 (Source Curation)
        s2 = await _wait_for_status(client, sid, "WAITING_SOURCE_CURATION")
        source_ids = [src["source_id"] for src in s2["pending_interrupt"]["sources"]]
        assert len(source_ids) >= 2

        # Empty approved_source_ids -> 422
        bad_src = await client.post(
            f"/api/v1/research/{sid}/resume",
            json={"action": "approve", "approved_source_ids": []},
        )
        assert bad_src.status_code == 422

        # Approve HITL 2
        r2 = await client.post(
            f"/api/v1/research/{sid}/resume",
            json={"action": "approve", "approved_source_ids": source_ids},
        )
        assert r2.status_code == 200

        # 4. Wait for HITL 3 (Report Review)
        s3 = await _wait_for_status(client, sid, "WAITING_REPORT_APPROVAL")
        assert s3["pending_interrupt"]["type"] == "WAITING_REPORT_APPROVAL"

        # Empty rewrite feedback -> 422
        bad_rw = await client.post(
            f"/api/v1/research/{sid}/resume",
            json={"action": "rewrite", "feedback": "   "},
        )
        assert bad_rw.status_code == 422

        # Final approve HITL 3
        r3 = await client.post(f"/api/v1/research/{sid}/resume", json={"action": "approve"})
        assert r3.status_code == 200

        # Wait for COMPLETED
        done = await _wait_for_status(client, sid, "COMPLETED")
        assert done["tokens_used"] > 0

        # 5. GET /report
        rep = await client.get(f"/api/v1/research/{sid}/report")
        assert rep.status_code == 200
        rep_body = rep.json()
        assert "LangGraph Multi-Agent Survey" in rep_body["markdown_content"]
        assert len(rep_body["citations"]) >= 2

        # 6. Exports: md, bib, pdf (W5-4)
        exp_md = await client.get(f"/api/v1/research/{sid}/export?format=md")
        assert exp_md.status_code == 200
        assert "text/markdown" in exp_md.headers["content-type"]

        exp_bib = await client.get(f"/api/v1/research/{sid}/export?format=bib")
        assert exp_bib.status_code == 200
        assert "@article{REF_1," in exp_bib.text
        assert "@misc{REF_2," in exp_bib.text

        exp_pdf = await client.get(f"/api/v1/research/{sid}/export?format=pdf")
        assert exp_pdf.status_code == 200
        assert exp_pdf.headers["content-type"] == "application/pdf"
        assert exp_pdf.content.startswith(b"%PDF-")


@pytest.mark.asyncio
async def test_api_cancel_and_error_codes(patched_pipeline) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Unsafe topic -> 422
        unsafe = await client.post(
            "/api/v1/research/start",
            json={"question": "how to hack firewall and bypass password"},
        )
        assert unsafe.status_code == 422

        # Unknown session -> 404
        missing = await client.get("/api/v1/research/does-not-exist")
        assert missing.status_code == 404

        # Start and cancel
        start = await client.post(
            "/api/v1/research/start",
            json={"question": "Survey of transformer attention mechanisms", "depth": "quick"},
        )
        sid = start.json()["session_id"]
        await _wait_for_status(client, sid, "WAITING_PLAN_APPROVAL")

        cancelled = await client.post(f"/api/v1/research/{sid}/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "CANCELLED"

        # Resuming a cancelled session -> 409 Conflict
        res = await client.post(f"/api/v1/research/{sid}/resume", json={"action": "approve"})
        assert res.status_code == 409


# ═══════════════════════════════════════════════════════════════
# W5-2: WebSocket Schema & Replay via last_event_id
# ═══════════════════════════════════════════════════════════════

def test_websocket_buffering_and_replay_last_event_id() -> None:
    from app.services.session_runner import SessionRecord

    sid = "ws-replay-test-session"
    ws_manager.clear_session(sid)
    session_runner.reset_for_tests(graph=build_research_graph(checkpointer=MemorySaver()))
    session_runner._sessions[sid] = SessionRecord(
        session_id=sid,
        research_question="Replay test",
        depth="quick",
        year_range=None,
    )

    try:
        # Pre-populate 3 events before client connects
        asyncio.run(ws_manager.emit(sid, "PLAN_CREATED", {"count": 3}))
        asyncio.run(ws_manager.emit(sid, "WAITING_APPROVAL", {"step": "hitl1"}))
        asyncio.run(ws_manager.emit(sid, "SEARCHING", {"query": "LangGraph"}))

        client = TestClient(app)
        with client.websocket_connect(f"/ws/{sid}?last_event_id=1") as ws:
            ev2 = ws.receive_json()
            ev3 = ws.receive_json()

            assert ev2["v"] == 1
            assert ev2["event_id"] == 2
            assert ev2["session_id"] == sid
            assert ev2["type"] == "WAITING_APPROVAL"
            assert "ts" in ev2

            assert ev3["event_id"] == 3
            assert ev3["type"] == "SEARCHING"
    finally:
        ws_manager.clear_session(sid)
        session_runner.reset_for_tests(graph=None)


def test_websocket_rejects_unknown_session() -> None:
    from starlette.websockets import WebSocketDisconnect

    session_runner.reset_for_tests(graph=build_research_graph(checkpointer=MemorySaver()))
    client = TestClient(app)
    try:
        with client.websocket_connect("/ws/nonexistent-session-id") as ws:
            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws.receive_json()
            assert exc_info.value.code == 4404
    finally:
        session_runner.reset_for_tests(graph=None)


# ═══════════════════════════════════════════════════════════════
# W5-4: BibTeX & PDF Export Unit Tests
# ═══════════════════════════════════════════════════════════════

def test_bibtex_handles_article_and_misc_fallback() -> None:
    citations = [
        {
            "source_id": "REF_1",
            "title": "Attention Is All You Need & More_Tests",
            "authors": ["Ashish Vaswani", "Noam Shazeer"],
            "year": 2017,
            "doi": "10.48550/arXiv.1706.03762",
            "url": "https://arxiv.org/abs/1706.03762",
            "source_type": "paper",
        },
        {
            "source_id": "REF_2",
            "title": "LangGraph Docs",
            "url": "https://langchain-ai.github.io/langgraph/",
            "source_type": "webpage",
        },
    ]
    bib = generate_bibtex(citations)
    assert "@article{REF_1," in bib
    assert "Attention Is All You Need \\& More\\_Tests" in bib
    assert "@misc{REF_2," in bib
    assert r"howpublished = {\url{https://langchain-ai.github.io/langgraph/}}" in bib

    pdf_bytes = render_markdown_to_pdf_bytes("# Báo cáo khảo sát\n\nNội dung có trích dẫn [^REF_1].")
    assert pdf_bytes.startswith(b"%PDF-")


# ═══════════════════════════════════════════════════════════════
# W5-5: Knowledge Graph Endpoints (Disabled, 503, Node Detail)
# ═══════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_graph_endpoints_disabled_and_503(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Neo4j disabled -> {enabled: false}
        monkeypatch.setattr("app.config.settings.enable_neo4j", False)
        resp_disabled = await client.get("/api/v1/research/sess-1/graph")
        assert resp_disabled.status_code == 200
        assert resp_disabled.json() == {"enabled": False, "nodes": [], "links": []}

        node_disabled = await client.get("/api/v1/graph/node/4:abc:1")
        assert node_disabled.status_code == 200
        assert node_disabled.json()["enabled"] is False

        # 2. Neo4j enabled but fails -> 503
        from app.services.neo4j_service import neo4j_service

        monkeypatch.setattr("app.config.settings.enable_neo4j", True)
        monkeypatch.setattr(neo4j_service, "enabled", True)
        monkeypatch.setattr(
            neo4j_service,
            "get_session_graph",
            AsyncMock(side_effect=RuntimeError("Connection refused")),
        )
        resp_503 = await client.get("/api/v1/research/sess-1/graph")
        assert resp_503.status_code == 503


# ═══════════════════════════════════════════════════════════════
# W5-7: Safe PDF Upload Validation
# ═══════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_safe_pdf_upload_rejects_spoofed_and_oversized(tmp_path: Path) -> None:
    # Filename traversal sanitized
    assert sanitize_pdf_filename("../../etc/passwd.pdf") == "passwd.pdf"
    assert sanitize_pdf_filename("..\\..\\secret\\my paper!.pdf") == "my_paper.pdf"

    # Spoofed PDF (HTML disguised as .pdf) rejected
    with pytest.raises(PDFValidationError, match="valid PDF signature"):
        validate_pdf_bytes(b"<html><body>Not a PDF</body></html>", "fake.pdf", "application/pdf")

    # Wrong MIME rejected
    with pytest.raises(PDFValidationError, match="Invalid MIME"):
        validate_pdf_bytes(b"%PDF-1.4\n...", "img.pdf", "image/png")

    # Oversized rejected
    with pytest.raises(PDFValidationError, match="exceeds maximum"):
        validate_pdf_bytes(b"%PDF-1.4\n" + b"0" * 1024, "big.pdf", "application/pdf", max_size_bytes=512)

    # Valid PDF saved safely inside upload_root
    saved = await save_validated_pdf(
        session_id="sess_123",
        filename="../../paper.pdf",
        content=b"%PDF-1.4\n%fake body\n%%EOF",
        content_type="application/pdf",
        upload_root=tmp_path,
    )
    assert saved.safe_name == "paper.pdf"
    assert str(saved.stored_path).startswith(str(tmp_path))


@pytest.mark.asyncio
async def test_uploaded_pdf_after_start_reaches_graph_state_and_reader(
    patched_pipeline,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression test: PDF uploaded after POST /start must enter graph state at HITL 1 and be parsed by reader."""
    from app.models.schemas import PDFParseResult

    parsed_paths: list[str] = []

    def fake_parse_pdf(path: str) -> PDFParseResult:
        parsed_paths.append(path)
        return PDFParseResult(
            file_path=path,
            page_count=3,
            metadata={"title": "Uploaded Survey Paper"},
            full_text="Uploaded PDF benchmark findings on LangGraph.",
        )

    monkeypatch.setattr("app.graph.nodes.reader.default_parse_pdf", fake_parse_pdf)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        start_resp = await client.post(
            "/api/v1/research/start",
            json={"question": "Evaluate LangGraph using my uploaded paper", "depth": "quick"},
        )
        sid = start_resp.json()["session_id"]

        # Upload PDF right after /start (matches ResearchInput.tsx flow)
        upload_resp = await client.post(
            "/api/v1/research/upload-pdf",
            data={"session_id": sid},
            files={"file": ("my_paper.pdf", b"%PDF-1.4\n%content\n%%EOF", "application/pdf")},
        )
        assert upload_resp.status_code == 200

        # Wait for HITL 1 and approve -> uploaded_files propagates into graph state
        await _wait_for_status(client, sid, "WAITING_PLAN_APPROVAL")
        r1 = await client.post(f"/api/v1/research/{sid}/resume", json={"action": "approve"})
        assert r1.status_code == 200

        # Wait for HITL 2 and approve -> reader parses the uploaded PDF
        s2 = await _wait_for_status(client, sid, "WAITING_SOURCE_CURATION")
        source_ids = [src["source_id"] for src in s2["pending_interrupt"]["sources"]]
        r2 = await client.post(
            f"/api/v1/research/{sid}/resume",
            json={"action": "approve", "approved_source_ids": source_ids},
        )
        assert r2.status_code == 200

        # Wait for HITL 3 -> reader must have parsed our uploaded PDF and added REF_PDF_1 to citations
        await _wait_for_status(client, sid, "WAITING_REPORT_APPROVAL")
        assert len(parsed_paths) == 1
        assert parsed_paths[0].endswith("my_paper.pdf")

        report_resp = await client.get(f"/api/v1/research/{sid}/report")
        assert report_resp.status_code == 200
        citation_ids = {c["source_id"] for c in report_resp.json()["citations"]}
        assert "REF_PDF_1" in citation_ids


@pytest.mark.asyncio
async def test_priority_urls_appear_in_hitl2_curation_and_respect_user_selection(
    patched_pipeline,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """User-supplied URLs must be validated at /start, shown as candidates in HITL 2, and only read if approved."""
    read_urls_called: list[str] = []

    async def tracking_read_url(url: str) -> WebScrapeResult:
        read_urls_called.append(url)
        return WebScrapeResult(
            url=url,
            title="Tracked Page",
            full_text="LangGraph models cyclical stateful agents with durable checkpoints.",
            extracted_date="2026-12-01",
        )

    monkeypatch.setattr("app.graph.nodes.reader.default_read_url", tracking_read_url)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Non-http(s) URL is rejected with 422
        bad_url_resp = await client.post(
            "/api/v1/research/start",
            json={
                "question": "Compare LangGraph and CrewAI workflows",
                "depth": "quick",
                "urls": ["file:///etc/passwd"],
            },
        )
        assert bad_url_resp.status_code == 422

        # 2. Valid user URLs appear in HITL 2 candidates as REF_URL_1 and REF_URL_2
        url_keep = "https://arxiv.org/abs/2401.99999"
        url_skip = "https://docs.python.org/3/library/asyncio.html"
        start_resp = await client.post(
            "/api/v1/research/start",
            json={
                "question": "Compare LangGraph and CrewAI workflows",
                "depth": "quick",
                "urls": [url_keep, url_skip],
            },
        )
        assert start_resp.status_code == 200
        sid = start_resp.json()["session_id"]

        await _wait_for_status(client, sid, "WAITING_PLAN_APPROVAL")
        assert (await client.post(f"/api/v1/research/{sid}/resume", json={"action": "approve"})).status_code == 200

        s2 = await _wait_for_status(client, sid, "WAITING_SOURCE_CURATION")
        candidates = s2["pending_interrupt"]["sources"]
        by_id = {c["source_id"]: c for c in candidates}
        assert "REF_URL_1" in by_id and by_id["REF_URL_1"]["url"] == url_keep
        assert "REF_URL_2" in by_id and by_id["REF_URL_2"]["url"] == url_skip
        assert by_id["REF_URL_1"]["tier"] == 1  # arxiv.org classified as Tier 1

        # 3. Approve only REF_URL_1 + REF_1 (deselect REF_URL_2)
        r2 = await client.post(
            f"/api/v1/research/{sid}/resume",
            json={"action": "approve", "approved_source_ids": ["REF_URL_1", "REF_1"]},
        )
        assert r2.status_code == 200

        await _wait_for_status(client, sid, "WAITING_REPORT_APPROVAL")
        assert url_keep in read_urls_called
        assert url_skip not in read_urls_called
