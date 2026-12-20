"""
Unit tests for v1.1 P2 — Structured Chunking, Long PDF Handling,
Structural Preview, and Upload-First Flow.

100% offline (no network, no real DB/LLM).
"""

from __future__ import annotations

import importlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest

from app.config import settings
from app.graph.nodes.planner import _extract_uploaded_pdf_preview
from app.graph.nodes.reader import _extract_pdf_year, reader_node
from app.main import app
from app.models.schemas import PDFParseResult, SourceMetadata
from app.prompts.planner_v1 import PlannedSubQuestion, PlannerResult
from app.services.chunking import (
    chunk_document_structured,
    extract_structural_preview,
    parse_markdown_sections,
    score_section_priority,
    split_prose_recursive,
    split_table_preserving_header,
    strip_references_section,
)
from app.services.llm_service import LLMResult
from app.services.qdrant_service import QdrantService
from app.services.session_runner import session_runner
from app.services.upload_service import (
    PDFValidationError,
    claim_pending_uploads,
    save_validated_pdf,
)
from app.tools.extract_findings import is_evidence_grounded_in_text

# ── 1. strip_references_section ──────────────────────────────────


def test_strip_references_removes_trailing_section_only() -> None:
    intro = (
        "# Paper Title\n\n"
        "## Table of Contents\n"
        "References\n\n"
        "## 1. Introduction\n"
        "Our method references several prior architectures for long-context retrieval. "
        + ("This is detailed introductory prose explaining motivation and background. " * 25)
    )
    body = (
        "\n\n## 2. Results\n"
        "We achieve 94.2% accuracy on the benchmark suite. "
        + ("Experimental measurements confirm consistent gains across datasets. " * 20)
    )
    refs = (
        "\n\n## References\n"
        "[1] Vaswani et al., Attention Is All You Need, 2017.\n"
        "[2] Lewis et al., Retrieval-Augmented Generation, 2020.\n"
    )
    full_doc = intro + body + refs

    stripped = strip_references_section(full_doc)
    assert "Vaswani et al." not in stripped
    assert "## References" not in stripped
    assert "Table of Contents" in stripped
    assert "Our method references several prior architectures" in stripped
    assert "We achieve 94.2% accuracy" in stripped


def test_strip_references_ignores_code_block_heading() -> None:
    doc = (
        "# Guide\n\n"
        + ("Background explanation of markdown formatting and parsing. " * 20)
        + "\n\n```markdown\n## References\n[1] Example inside code\n```\n\n"
        "## Conclusion\nFinal summary sentence preserved."
    )
    stripped = strip_references_section(doc)
    assert "Final summary sentence preserved." in stripped


# ── 2. Markdown tables & recursive prose splitting ───────────────


def test_short_table_kept_intact_and_long_table_repeats_header() -> None:
    header = "| Model | Latency (ms) | F1-score |"
    sep = "| --- | ---: | ---: |"
    short_table = "\n".join([header, sep, "| ModelA | 12.1 | 0.91 |", "| ModelB | 18.4 | 0.93 |"])

    assert split_table_preserving_header(short_table, max_chars=500) == [short_table]

    rows = [f"| BenchmarkModel_{i:02d} | {10 + i}.5 | 0.{80 + (i % 19):02d} |" for i in range(30)]
    long_table = "\n".join([header, sep, *rows])

    parts = split_table_preserving_header(long_table, max_chars=260)
    assert len(parts) > 2
    for part in parts:
        part_lines = part.splitlines()
        assert part_lines[0] == header
        assert part_lines[1] == sep
        assert len(part_lines) >= 3  # header + sep + at least 1 data row

    # Every original data row must appear in exactly one chunk
    all_rows_out = [ln for p in parts for ln in p.splitlines()[2:]]
    assert all_rows_out == rows


def test_split_prose_recursive_respects_boundaries_and_overlap() -> None:
    paragraphs = [
        f"Paragraph {i}: Deep research agents require careful citation verification. "
        f"This sentence provides concrete evidence for test case {i}."
        for i in range(12)
    ]
    text = "\n\n".join(paragraphs)
    chunks = split_prose_recursive(text, chunk_size=320, overlap=60)
    assert len(chunks) >= 3
    for ch in chunks:
        assert len(ch) <= 320
        assert ch.strip()

    # Single massive unbroken token falls back cleanly without infinite loop
    huge_token = "A" * 250
    token_chunks = split_prose_recursive(huge_token, chunk_size=100, overlap=0)
    assert [len(c) for c in token_chunks] == [100, 100, 50]


def test_parse_markdown_sections_handles_plain_headings_and_code() -> None:
    plain_doc = (
        "1. Introduction\n"
        "Introductory paragraph explaining the problem.\n\n"
        "2. Methodology\n"
        "```python\n# not a heading\nx = 1\n```\n\n"
        "Results\n"
        "Accuracy reached 91.5% on dev set."
    )
    sections = parse_markdown_sections(plain_doc)
    paths = [s.section_path for s in sections if s.section_path]
    assert any("Introduction" in p for p in paths)
    assert any("Methodology" in p for p in paths)
    assert any("Results" in p for p in paths)
    assert not any("not a heading" in p for p in paths)


# ── 3. Priority scoring & 30k-char 12-section paper retention ────


def test_priority_scoring_and_12_section_long_paper_retention() -> None:
    assert score_section_priority("Abstract") == 100
    assert score_section_priority("4. Experiments > 4.2 Ablation") == 95
    assert score_section_priority("3. Related Work", has_table=True) == 95
    assert score_section_priority("1. Introduction > 1.2 Proposed Method") == 85
    assert score_section_priority("6. Conclusion and Limitations") == 80
    assert score_section_priority("1. Introduction") == 65
    assert score_section_priority("2. Related Work") == 45
    assert score_section_priority("Appendix A") == 30
    assert score_section_priority("Custom Notes") == 60
    # Paper title containing keywords like "Benchmark" must not inflate unrelated child sections
    assert score_section_priority("Long Benchmark Study > 8. Qualitative Case Study") == 60
    assert score_section_priority("4. Experiments > 4.2 Setup") == 95

    filler_low = "Detailed scholarly analysis discussing prior multi-agent orchestration literature. " * 42  # ~3400 chars
    filler_med = "Concise technical details explaining system components and trade-offs. " * 24  # ~1700 chars
    table_block = (
        "| System | SRR (%) | Latency (s) |\n"
        "| --- | ---: | ---: |\n"
        "| Mowsis v1.1 | 96.4 | 1.8 |\n"
        "| Baseline | 78.2 | 4.5 |"
    )
    paper = "\n\n".join(
        [
            "# Long Benchmark Study",
            "## Abstract\n" + "We propose structured chunking for scientific RAG. " * 12,
            "## 1. Introduction\n" + filler_low,
            "## 2. Background\n" + filler_low,
            "## 3. Related Work\n" + filler_low,
            "## 4. Literature Review\n" + filler_low,
            "## 5. Methodology\n" + "Our markdown-aware splitter preserves tables and headings. " * 28,
            "## 6. System Architecture\n" + filler_med,
            "## 7. Experiments\n" + table_block + "\n\n" + "Ablation improves recall by 19 points. " * 20,
            "## 8. Qualitative Case Study\n" + filler_low,
            "## 9. Conclusion\n" + "Structured chunking eliminates lost results sections. " * 12,
            "## 10. Appendix A\n" + filler_low,
            "## 11. Supplementary Notes\n" + filler_low,
            "## 12. References\n[1] Old Paper 2019.\n[2] Another Paper 2020.",
        ]
    )
    assert len(paper) > 28_000

    # Web/search cap (max_chunks=6) retains key sections & preserves reading order
    web_chunks = chunk_document_structured(
        paper,
        title="Long Benchmark Study",
        year=2025,
        chunk_size=2400,
        chunk_overlap=200,
        max_chunks=6,
    )
    assert len(web_chunks) == 6
    web_indices = [c.original_index for c in web_chunks]
    assert web_indices == sorted(web_indices)

    web_sections = " | ".join(c.section_path for c in web_chunks)
    assert "Abstract" in web_sections
    assert "Methodology" in web_sections
    assert "Experiments" in web_sections
    assert "Conclusion" in web_sections
    assert "Appendix A" not in web_sections
    assert "References" not in web_sections
    assert any(c.has_table and "Mowsis v1.1 | 96.4" in c.raw_body for c in web_chunks)

    # Uploaded PDF cap (max_chunks=12) keeps even more sections
    pdf_chunks = chunk_document_structured(
        paper,
        title="Long Benchmark Study",
        year=2025,
        chunk_size=2400,
        chunk_overlap=200,
        max_chunks=settings.pdf_max_chunks,
    )
    assert len(pdf_chunks) == 12
    assert [c.original_index for c in pdf_chunks] == sorted(c.original_index for c in pdf_chunks)


# ── 4. Context prefix, grounding & Qdrant payload ────────────────


@pytest.mark.asyncio
async def test_prefix_grounding_and_qdrant_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    doc = (
        "# Attention Re-evaluated\n\n"
        "## Abstract\n"
        "We show that sparse attention cuts memory footprint by 42% on long sequences.\n\n"
        "## 4. Results\n"
        "| Method | Memory |\n| --- | --- |\n| Sparse | 58% |\n"
    )
    chunks = chunk_document_structured(doc, title="Attention Re-evaluated", year=2024, max_chunks=6)
    assert len(chunks) >= 2
    assert chunks[0].text.startswith("[Source: Attention Re-evaluated (2024) | Section:")

    quote = "sparse attention cuts memory footprint by 42% on long sequences"
    assert is_evidence_grounded_in_text(quote, chunks[0].text)
    assert is_evidence_grounded_in_text(quote, doc)

    # Verify QdrantService stores new structural payload fields
    upserted: list[Any] = []

    class _FakeQdrantClient:
        async def upsert(self, collection_name: str, points: list[Any]) -> None:
            upserted.extend(points)

    class _FakeEmbed:
        async def embed_texts(self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
            return [[0.2] * 768 for _ in texts]

    qm = importlib.import_module("app.services.qdrant_service")
    monkeypatch.setattr(qm, "embedding_service", _FakeEmbed())

    svc = QdrantService(client=_FakeQdrantClient())  # type: ignore[arg-type]
    count = await svc.ingest_document(
        session_id="sess_p2",
        source_id="REF_PDF_1",
        content=doc,
        source_type="uploaded_pdf",
        title="Attention Re-evaluated",
        year=2024,
        max_chunks=12,
    )
    assert count == len(upserted)
    first_payload = upserted[0].payload
    assert first_payload["section_path"]
    assert isinstance(first_payload["section_priority"], int)
    assert isinstance(first_payload["has_table"], bool)
    assert "original_index" in first_payload
    assert first_payload["text"].startswith("[Source: Attention Re-evaluated (2024) | Section:")


@pytest.mark.asyncio
async def test_reader_passes_year_and_pdf_max_chunks() -> None:
    assert _extract_pdf_year({"creationDate": "D:20231105120000Z"}) == 2023
    assert _extract_pdf_year({"year": "2025"}) == 2025
    assert _extract_pdf_year({"title": "No year"}) is None

    captured_calls: list[dict[str, Any]] = []
    mock_qdrant = MagicMock()

    async def fake_ingest(**kwargs: Any) -> int:
        captured_calls.append(kwargs)
        return 1

    mock_qdrant.ingest_document = fake_ingest

    def fake_parse_pdf(path: str) -> PDFParseResult:
        return PDFParseResult(
            file_path=path,
            page_count=18,
            metadata={"title": "Long PDF Survey", "creationDate": "D:20240601000000Z"},
            full_text="## Abstract\nComprehensive survey on agentic workflows.",
        )

    src = SourceMetadata(
        source_id="REF_1",
        url="https://example.org/paper",
        title="Paper 2022",
        year=2022,
        source_type="paper",
        content_snippet="A useful abstract about transformers and retrieval.",
    )
    state: dict[str, Any] = {
        "session_id": "sess_reader_p2",
        "sources": [src],
        "approved_source_ids": ["REF_1"],
        "user_uploaded_files": ["/tmp/long_survey.pdf"],
    }

    async def empty_url(_url: str) -> Any:
        return SimpleNamespace(url=_url, title="", full_text="")

    out = await reader_node(
        state,  # type: ignore[arg-type]
        read_url_fn=empty_url,
        parse_pdf_fn=fake_parse_pdf,
        qdrant=mock_qdrant,
    )
    assert len(captured_calls) == 2

    paper_call = next(c for c in captured_calls if c["source_id"] == "REF_1")
    assert paper_call["year"] == 2022
    assert paper_call.get("max_chunks") is None

    pdf_call = next(c for c in captured_calls if c["source_id"] == "REF_PDF_1")
    assert pdf_call["year"] == 2024
    assert pdf_call["max_chunks"] == settings.pdf_max_chunks == 12
    assert out["sources"][0].year == 2024


# ── 5. extract_structural_preview & upload-first API flow ────────


def test_extract_structural_preview_captures_abstract_outline_and_conclusion(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    long_pdf_text = "\n\n".join(
        [
            "# Scalable Graph RAG for Scientific Literature",
            "## Abstract\nWe introduce Scalable Graph RAG combining structural chunking with citation audits.",
            "## 1. Introduction\n" + ("Long introduction text discussing motivations and scope. " * 40),
            "## 2. Proposed Architecture\n" + ("Detailed architecture description across modules. " * 40),
            "## 3. Experimental Results\n" + ("Evaluation on 10 benchmarks with strong ablations. " * 40),
            "## 4. Conclusion\nOur system achieves 97% citation fidelity while cutting token cost by 35%.",
            "## References\n[1] Doe et al., 2021.",
        ]
    )
    assert len(long_pdf_text) > 5000

    preview = extract_structural_preview(long_pdf_text, max_chars=3000)
    assert len(preview) <= 3000
    assert "Scalable Graph RAG" in preview
    assert "combining structural chunking with citation audits" in preview
    assert "2. Proposed Architecture" in preview
    assert "3. Experimental Results" in preview
    assert "97% citation fidelity" in preview
    assert "Doe et al." not in preview

    # Unstructured text falls back to head + tail within max_chars
    unstructured = "HEAD_MARKER " + ("plain sentence without headings. " * 200) + " TAIL_MARKER"
    fallback = extract_structural_preview(unstructured, max_chars=1000)
    assert len(fallback) <= 1000
    assert "HEAD_MARKER" in fallback
    assert "TAIL_MARKER" in fallback

    # _extract_uploaded_pdf_preview uses structural preview (> 1200 chars preserved up to 3000)
    fake_pdf = tmp_path / "survey.pdf"
    fake_pdf.write_bytes(b"%PDF-1.4\n%%EOF")
    monkeypatch.setattr(
        "app.graph.nodes.planner.parse_pdf",
        lambda _p: PDFParseResult(file_path=str(fake_pdf), page_count=12, full_text=long_pdf_text),
    )
    planner_preview = _extract_uploaded_pdf_preview([str(fake_pdf)])
    assert planner_preview is not None
    assert "97% citation fidelity" in planner_preview


@pytest.mark.asyncio
async def test_upload_first_api_attaches_pdf_before_planner_runs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    upload_root = tmp_path / "uploads"
    # Verify claim_pending_uploads safety checks
    saved = await save_validated_pdf(
        session_id=None,
        filename="seed.pdf",
        content=b"%PDF-1.4\n%body\n%%EOF",
        content_type="application/pdf",
        upload_root=upload_root,
    )
    assert "_pending" in str(saved.stored_path)
    with pytest.raises(PDFValidationError):
        claim_pending_uploads(["../escape"], "sess_1", upload_root=upload_root)
    with pytest.raises(PDFValidationError):
        claim_pending_uploads(["nonexistent99"], "sess_1", upload_root=upload_root)

    # Now exercise full REST upload-first flow -> planner_node receives file path on loop 0
    monkeypatch.setattr("app.services.upload_service.DEFAULT_UPLOAD_ROOT", upload_root)

    captured_prompts: list[str] = []

    class _MockLLM:
        async def generate_structured(self, prompt: str, response_schema: Any, **kwargs: Any) -> LLMResult:
            if response_schema == PlannerResult:
                captured_prompts.append(prompt)
                return LLMResult(
                    data=PlannerResult(
                        domain="AI Systems",
                        constraints=[],
                        sub_questions=[
                            PlannedSubQuestion(id="sq_1", question="Graph RAG design", target_source="academic", rationale="r1"),
                            PlannedSubQuestion(id="sq_2", question="Structured chunking benchmarks", target_source="academic", rationale="r2"),
                            PlannedSubQuestion(id="sq_3", question="Citation audit tooling", target_source="web", rationale="r3"),
                        ],
                    ),
                    total_tokens=100,
                )
            raise AssertionError(f"Unexpected schema: {response_schema}")

    monkeypatch.setattr(
        "app.graph.nodes.planner.parse_pdf",
        lambda path: PDFParseResult(
            file_path=path,
            page_count=10,
            full_text=(
                "# Foundation PDF Paper\n\n"
                "## Abstract\nUNIQUE_PDF_PREVIEW_TOKEN_V11 inside abstract.\n\n"
                "## 2. Method\n" + ("Method prose filler. " * 120) + "\n\n"
                "## 3. Conclusion\nUNIQUE_CONCLUSION_TOKEN_V11 at end."
            ),
        ),
    )

    from langgraph.checkpoint.memory import MemorySaver

    from app.graph.workflow import build_research_graph

    monkeypatch.setattr("app.graph.nodes.planner.default_llm_service", _MockLLM())
    session_runner.reset_for_tests(graph=build_research_graph(checkpointer=MemorySaver()))

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Reject bad file_id at /start
        bad_start = await client.post(
            "/api/v1/research/start",
            json={
                "question": "Evaluate Graph RAG with my uploaded PDF",
                "depth": "quick",
                "uploaded_file_ids": ["../../bad"],
            },
        )
        assert bad_start.status_code == 422

        # 2. Pre-upload PDF WITHOUT session_id
        up_resp = await client.post(
            "/api/v1/research/upload-pdf",
            files={"file": ("foundation.pdf", b"%PDF-1.4\n%content\n%%EOF", "application/pdf")},
        )
        assert up_resp.status_code == 200
        file_id = up_resp.json()["file_id"]

        # 3. Start session WITH uploaded_file_ids
        start_resp = await client.post(
            "/api/v1/research/start",
            json={
                "question": "Evaluate Graph RAG with my uploaded PDF",
                "depth": "quick",
                "uploaded_file_ids": [file_id],
            },
        )
        assert start_resp.status_code == 200
        sid = start_resp.json()["session_id"]

        # Wait for planner -> HITL 1
        rec = session_runner.get_record(sid)
        assert rec.task is not None
        await rec.task

        assert rec.status == "WAITING_PLAN_APPROVAL"
        assert len(rec.uploaded_files) == 1
        assert sid in rec.uploaded_files[0]
        assert captured_prompts
        assert "UNIQUE_PDF_PREVIEW_TOKEN_V11" in captured_prompts[0]
        assert "UNIQUE_CONCLUSION_TOKEN_V11" in captured_prompts[0]
