"""
Local E2E / UAT Backend Server with FakeLLM & Deterministic Data (W5-8).

Runs the real FastAPI + LangGraph + WebSocket server on port 8000 without requiring
external API keys or running Docker databases, ideal for browser UAT and Playwright E2E.

Usage:
    backend\\.venv\\Scripts\\python scripts/run_demo_backend.py
"""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import uvicorn
from langgraph.checkpoint.memory import MemorySaver

import app.graph.nodes.extractor as extractor_mod
import app.graph.nodes.planner as planner_mod
import app.graph.nodes.reader as reader_mod
import app.graph.nodes.reflector as reflector_mod
import app.graph.nodes.searcher as searcher_mod
import app.graph.nodes.synthesizer as synthesizer_mod
import app.services.report_sections as report_sections_mod
from app.config import settings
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
from app.services.golden_replay import (
    GoldenReplayLLM,
    GoldenReplayStore,
    build_golden_tool_doubles,
)
from app.services.llm_service import LLMResult
from app.services.neo4j_service import neo4j_service
from app.services.session_runner import session_runner


class DemoFakeLLM:
    """Deterministic LLM double producing realistic IT survey outputs."""

    def __init__(self, delay_scale: float = 1.0) -> None:
        self._delay_scale = max(0.0, delay_scale)

    async def _sleep(self, seconds: float) -> None:
        delay = seconds * self._delay_scale
        if delay > 0:
            await asyncio.sleep(delay)

    async def generate_structured(self, prompt: str, response_schema: type[Any], **kwargs: Any) -> LLMResult[Any]:
        await self._sleep(0.4)
        if response_schema == PlannerResult:
            return LLMResult(
                data=PlannerResult(
                    domain="Multi-Agent AI Systems",
                    constraints=["2023-2026", "Production orchestration"],
                    sub_questions=[
                        PlannedSubQuestion(
                            id="sq_1",
                            question="Stateful cyclic graph orchestration in LangGraph vs CrewAI",
                            target_source="academic",
                            rationale="Architectural foundations",
                        ),
                        PlannedSubQuestion(
                            id="sq_2",
                            question="AutoGen multi-agent conversation patterns and latency benchmarks",
                            target_source="academic",
                            rationale="Empirical comparison",
                        ),
                        PlannedSubQuestion(
                            id="sq_3",
                            question="Human-in-the-loop checkpointing and failure recovery in LLM agents",
                            target_source="web",
                            rationale="Production reliability",
                        ),
                    ],
                ),
                input_tokens=420,
                output_tokens=280,
                total_tokens=700,
            )

        if response_schema == ReflectorResult:
            return LLMResult(
                data=ReflectorResult(
                    sub_question_evaluations=[
                        SubQuestionEvaluation(
                            sub_question_id="sq_1",
                            sub_question_text="Stateful cyclic graph orchestration",
                            coverage_score=0.92,
                            evidence_found="Detailed graph state vs role-based delegation comparison retrieved.",
                        ),
                        SubQuestionEvaluation(
                            sub_question_id="sq_2",
                            sub_question_text="AutoGen benchmarks",
                            coverage_score=0.84,
                            evidence_found="Benchmark metrics and latency profiles verified.",
                        ),
                        SubQuestionEvaluation(
                            sub_question_id="sq_3",
                            sub_question_text="HITL checkpointing",
                            coverage_score=0.88,
                            evidence_found="Interrupt-node durability verified.",
                        ),
                    ],
                    overall_assessment="Độ phủ đạt 88% (>= 75%), đủ căn cứ tổng hợp báo cáo 5 phần.",
                    contradictions=[],
                    recommended_gaps=[],
                ),
                input_tokens=850,
                output_tokens=310,
                total_tokens=1160,
            )

        raise ValueError(f"Unsupported schema in demo server: {response_schema}")

    async def generate_text(self, prompt: str, **kwargs: Any) -> LLMResult[str]:
        await self._sleep(0.5)
        if "<<<REPORT_BODY_START>>>" in prompt:
            body_match = re.search(
                r"<<<REPORT_BODY_START>>>\s*(.*?)\s*<<<REPORT_BODY_END>>>",
                prompt,
                flags=re.DOTALL,
            )
            src_body = body_match.group(1).strip() if body_match else ""
            if "academic English" in prompt:
                return LLMResult(
                    data=(
                        "# Multi-Agent Architecture Survey: LangGraph, CrewAI, and AutoGen\n\n"
                        "## 1. Executive Summary\n"
                        "Modern AI agent orchestration frameworks diverge across execution-control models. "
                        "LangGraph employs a cyclic state graph with durable checkpoints enabling deterministic HITL pause/resume [^REF_1]. "
                        "AutoGen focuses on flexible multi-agent conversations [^REF_2], while CrewAI optimizes role-based crew workflows [^REF_3].\n\n"
                        "## 2. Background & Core Mechanisms\n"
                        "LLM agent orchestration requires long-context state persistence, reflective convergence control, and citation hallucination prevention [^REF_1]. "
                        "Separating Human-in-the-loop checkpoints into independent nodes avoids re-executing costly LLM calls upon PostgreSQL resume [^REF_3].\n\n"
                        "## 3. In-Depth Analysis & Comparison Matrix\n"
                        "| Framework | Orchestration | HITL & Checkpoint | Flow Control | Source |\n"
                        "|---|---|---|---|---|\n"
                        "| **LangGraph** | Cyclic State Graph | Native `interrupt()` + PostgresSaver | Very high (deterministic) | [^REF_1] |\n"
                        "| **AutoGen** | Conversational Multi-Agent | HumanProxyAgent | Medium-High | [^REF_2] |\n"
                        "| **CrewAI** | Role-Based Crew & Flows | Task callback / Flow | Medium | [^REF_3] |\n\n"
                        "## 4. Limitations & Open Discussion\n"
                        "Token cost and latency can escalate without a hard `SessionBudget` and reflection loop circuit breaker [^REF_2]. "
                        "External web content also requires prompt-injection delimiters and verbatim evidence grounding [^REF_3]."
                    ),
                    input_tokens=600,
                    output_tokens=320,
                    total_tokens=920,
                    model="demo-fake-gemini",
                )
            return LLMResult(
                data=src_body,
                input_tokens=600,
                output_tokens=320,
                total_tokens=920,
                model="demo-fake-gemini",
            )

        revision_banner = ""
        if "[HITL 3 REWRITE INSTRUCTIONS]" in prompt:
            prior_nums = [int(n) for n in re.findall(r"Bản hiệu chỉnh #(\d+)", prompt)]
            rev_num = max(prior_nums, default=0) + 1
            fb_delim = re.search(
                r"<<<REVIEWER_FEEDBACK_START>>>\s*(.*?)\s*<<<REVIEWER_FEEDBACK_END>>>",
                prompt,
                flags=re.DOTALL,
            )
            fb_match = re.search(r"Reviewer Feedback:\s*(.+)", prompt)
            sec_match = re.search(r"requested revisions for\s*(.+)\.", prompt)
            feedback_text = (
                fb_delim.group(1).strip()
                if fb_delim
                else (fb_match.group(1).strip() if fb_match else "Đã điều chỉnh theo yêu cầu.")
            )
            sections_text = sec_match.group(1).strip() if sec_match else "toàn bộ báo cáo"
            ref_tag = "[^REF_1]" if rev_num % 2 == 1 else "[^REF_2]"
            revision_banner = (
                f"> **Bản hiệu chỉnh #{rev_num}** ({sections_text}): "
                f"Đã cập nhật phân tích theo phản hồi \"{feedback_text}\" dựa trên bằng chứng đối soát {ref_tag}.\n\n"
            )
            if "[HITL 3 SURGICAL SECTION REWRITE]" in prompt:
                target_match = re.search(
                    r"<<<TARGET_SECTIONS_START>>>\s*(.*?)\s*<<<TARGET_SECTIONS_END>>>",
                    prompt,
                    flags=re.DOTALL,
                )
                if target_match:
                    target_md = target_match.group(1).strip()
                    t_lines = target_md.splitlines()
                    surgical_out = (
                        t_lines[0] + "\n\n" + revision_banner + "\n".join(t_lines[1:]).lstrip()
                        if t_lines and t_lines[0].startswith("## ")
                        else revision_banner + target_md
                    )
                    return LLMResult(
                        data=surgical_out,
                        input_tokens=800,
                        output_tokens=320,
                        total_tokens=1120,
                        model="demo-fake-gemini",
                    )

        report_md = (
            "# Khảo sát Kiến trúc Hệ thống Multi-Agent: LangGraph, CrewAI và AutoGen\n\n"
            f"{revision_banner}"
            "## 1. Tóm tắt Điều hành (Executive Summary)\n"
            "Các framework điều phối tác nhân AI hiện đại phân hóa rõ rệt theo mô hình kiểm soát luồng thực thi. "
            "LangGraph sử dụng đồ thị trạng thái có chu trình (cyclic state machine) với cơ chế checkpoint bền vững cho phép tạm dừng và khôi phục HITL tất định [^REF_1]. "
            "Trong khi đó, AutoGen tập trung vào mô hình hội thoại đa tác nhân linh hoạt [^REF_2], còn CrewAI tối ưu hóa phân vai nhiệm vụ theo quy trình nhóm [^REF_3].\n\n"
            "## 2. Bối cảnh & Cơ sở Lý thuyết\n"
            "Bài toán điều phối LLM Agent đòi hỏi khả năng duy trì ngữ cảnh dài, kiểm soát vòng lặp phản tư và ngăn chặn ảo giác trích dẫn [^REF_1]. "
            "Việc tách rời các điểm ngắt Human-in-the-loop thành node độc lập giúp hệ thống tránh gọi lại LLM tốn kém khi người dùng resume phiên từ PostgreSQL checkpointer [^REF_3].\n\n"
            "## 3. Phân tích Chuyên sâu & Ma trận So sánh\n"
            "| Framework | Mô hình điều phối | Hỗ trợ HITL & Checkpoint | Độ kiểm soát luồng | Nguồn |\n"
            "|---|---|---|---|---|\n"
            "| **LangGraph** | Cyclic State Graph | Native `interrupt()` + PostgresSaver | Rất cao (tất định) | [^REF_1] |\n"
            "| **AutoGen** | Conversational Multi-Agent | HumanProxyAgent | Trung bình - Cao | [^REF_2] |\n"
            "| **CrewAI** | Role-Based Crew & Flows | Task callback / Flow | Trung bình | [^REF_3] |\n\n"
            "## 4. Hạn chế & Thảo luận mở\n"
            "Chi phí token và độ trễ có thể tăng nhanh nếu thiếu ngân sách phiên cứng (`SessionBudget`) và bộ chặn vòng lặp phản tư [^REF_2]. "
            "Ngoài ra, dữ liệu thu thập từ web cần được đóng gói chống prompt injection và xác thực bằng chứng gốc trước khi tổng hợp [^REF_3].\n\n"
            "## 5. Danh mục Tài liệu Tham khảo\n"
            "- [^REF_1]: Alice Nguyen, Bob Tran, \"Stateful Cyclic Graphs for Production LLM Agents\", 2024, DOI: 10.48550/arXiv.2405.12345\n"
            "- [^REF_2]: Qingyun Wu et al., \"AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation\", 2023, DOI: 10.48550/arXiv.2308.08155\n"
            "- [^REF_3]: LangChain Engineering, \"Human-in-the-Loop Checkpointing Patterns for Multi-Agent Systems\", 2025, https://docs.langchain.com/langgraph/hitl\n"
        )
        return LLMResult(data=report_md, input_tokens=1600, output_tokens=940, total_tokens=2540)


def install_demo_doubles(delay_scale: float = 1.0) -> None:
    """Wire deterministic doubles into the running FastAPI app."""
    scale = max(0.0, delay_scale)
    fake_llm = DemoFakeLLM(delay_scale=scale)
    planner_mod.default_llm_service = fake_llm  # type: ignore[assignment]
    reflector_mod.default_llm_service = fake_llm  # type: ignore[assignment]
    synthesizer_mod.default_llm_service = fake_llm  # type: ignore[assignment]
    report_sections_mod.default_llm_service = fake_llm  # type: ignore[assignment]

    async def fake_papers(query: str, **kwargs: Any) -> list[PaperSearchResult]:
        if scale > 0:
            await asyncio.sleep(0.2 * scale)
        return [
            PaperSearchResult(
                paper_id="p_lg_2024",
                title="Stateful Cyclic Graphs for Production LLM Agents",
                abstract="Demonstrates durable checkpointing and deterministic HITL interrupts in cyclic agent graphs.",
                authors=["Alice Nguyen", "Bob Tran"],
                citation_count=128,
                year=2024,
                doi="10.48550/arXiv.2405.12345",
                url="https://arxiv.org/abs/2405.12345",
            ),
            PaperSearchResult(
                paper_id="p_ag_2023",
                title="AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation",
                abstract="Introduces customizable conversable agents for collaborative problem solving and tool execution.",
                authors=["Qingyun Wu", "Gagan Bansal", "Jieyu Zhang"],
                citation_count=940,
                year=2023,
                doi="10.48550/arXiv.2308.08155",
                url="https://arxiv.org/abs/2308.08155",
            ),
        ]

    async def fake_web(query: str, **kwargs: Any) -> list[WebSearchResult]:
        if scale > 0:
            await asyncio.sleep(0.2 * scale)
        return [
            WebSearchResult(
                title="Human-in-the-Loop Checkpointing Patterns for Multi-Agent Systems",
                url="https://docs.langchain.com/langgraph/hitl",
                content_snippet="Separate HITL interrupt nodes avoid re-invoking LLMs upon resume.",
                relevance_score=0.95,
            )
        ]

    async def fake_read_url(url: str) -> WebScrapeResult:
        return WebScrapeResult(
            url=url,
            title="Agent Architecture Reference",
            full_text="Cyclic state machines enable durable checkpoints and deterministic HITL workflows.",
            extracted_date="2026-11-24",
        )

    mock_qdrant = MagicMock()
    mock_qdrant.initialize = AsyncMock(return_value=None)
    mock_qdrant.close = AsyncMock(return_value=None)
    mock_qdrant.ingest_document = AsyncMock(return_value=3)
    mock_qdrant.search = AsyncMock(
        return_value=[
            {"source_id": "REF_1", "content": "Cyclic state machines enable durable checkpoints."},
            {"source_id": "REF_2", "content": "AutoGen enables multi-agent conversations."},
        ]
    )

    async def fake_extract(**kwargs: Any) -> ExtractedKnowledge:
        return ExtractedKnowledge(
            findings=[
                ExtractedFinding(
                    claim="LangGraph uses cyclic state machines with durable checkpoints",
                    evidence="durable checkpoints",
                    source_ids=["REF_1"],
                    confidence_score=0.95,
                ),
                ExtractedFinding(
                    claim="AutoGen models multi-agent workflows via conversable agents",
                    evidence="multi-agent conversations",
                    source_ids=["REF_2"],
                    confidence_score=0.91,
                ),
            ],
            entities=[],
        )

    searcher_mod.default_search_papers = fake_papers  # type: ignore[assignment]
    searcher_mod.default_search_web = fake_web  # type: ignore[assignment]
    reader_mod.default_read_url = fake_read_url  # type: ignore[assignment]
    reader_mod.default_qdrant_service = mock_qdrant
    extractor_mod.default_qdrant_service = mock_qdrant
    extractor_mod.default_extract_key_findings = fake_extract  # type: ignore[assignment]

    # Disable live external citation link checks in offline demo mode
    settings.enable_live_citation_link_check = False

    # Provide a rich deterministic Knowledge Graph subgraph for Screen 4 UAT
    settings.enable_neo4j = True
    neo4j_service.enabled = True
    neo4j_service.initialize = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.close = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.merge_source_node = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.merge_author_and_link = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.merge_finding_node = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.merge_concept_node = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.link_source_discusses_concept = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.create_paper_node = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.create_author_and_link = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.create_finding_node = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.link_finding_to_source = AsyncMock(return_value=None)  # type: ignore[method-assign]

    demo_nodes = [
        {"id": "n1", "label": "Source", "properties": {"ref_id": "REF_1", "title": "Stateful Cyclic Graphs for Production LLM Agents", "year": 2024}},
        {"id": "n2", "label": "Source", "properties": {"ref_id": "REF_2", "title": "AutoGen: Multi-Agent Conversation", "year": 2023}},
        {"id": "n3", "label": "Source", "properties": {"ref_id": "REF_3", "title": "HITL Checkpointing Patterns", "year": 2025}},
        {"id": "n4", "label": "Concept", "properties": {"name": "LangGraph", "description": "Cyclic state machine orchestrator"}},
        {"id": "n5", "label": "Concept", "properties": {"name": "HITL Checkpointing", "description": "Durable interrupt/resume workflow"}},
        {"id": "n6", "label": "Author", "properties": {"name": "Alice Nguyen", "author_id": "a_001"}},
        {"id": "n7", "label": "Author", "properties": {"name": "Qingyun Wu", "author_id": "a_002"}},
        {"id": "n8", "label": "Finding", "properties": {"claim": "Separate HITL nodes prevent duplicate LLM calls on resume", "confidence": 0.95}},
    ]
    demo_links = [
        {"source": "n6", "target": "n1", "type": "AUTHORED"},
        {"source": "n7", "target": "n2", "type": "AUTHORED"},
        {"source": "n1", "target": "n4", "type": "DISCUSSES"},
        {"source": "n1", "target": "n5", "type": "DISCUSSES"},
        {"source": "n3", "target": "n5", "type": "DISCUSSES"},
        {"source": "n8", "target": "n1", "type": "EXTRACTED_FROM"},
        {"source": "n8", "target": "n3", "type": "SUPPORTS"},
    ]

    async def fake_get_graph(session_id: str) -> dict[str, Any]:
        return {"enabled": True, "nodes": demo_nodes, "links": demo_links}

    async def fake_get_node_detail(
        node_id: str,
        session_id: str | None = None,
    ) -> dict[str, Any] | None:
        node = next((n for n in demo_nodes if n["id"] == node_id), None)
        if not node:
            return None
        neighbors = []
        for link in demo_links:
            if link["source"] == node_id:
                other = next((n for n in demo_nodes if n["id"] == link["target"]), None)
                if other:
                    neighbors.append({**other, "relationship": link["type"]})
            elif link["target"] == node_id:
                other = next((n for n in demo_nodes if n["id"] == link["source"]), None)
                if other:
                    neighbors.append({**other, "relationship": link["type"]})
        return {"enabled": True, "node": node, "neighbors": neighbors}

    neo4j_service.get_session_graph = fake_get_graph  # type: ignore[method-assign]
    neo4j_service.get_node_detail = fake_get_node_detail  # type: ignore[method-assign]

    session_runner.reset_for_tests(graph=build_research_graph(checkpointer=MemorySaver()))

    # Replace lifespan so demo server does not require local Postgres/Qdrant/Neo4j
    @asynccontextmanager
    async def demo_lifespan(_app: Any):
        yield

    app.router.lifespan_context = demo_lifespan


def install_golden_replay_doubles(
    delay_scale: float = 0.6,
    pinned_tc: str | None = None,
) -> GoldenReplayStore:
    """
    Wire W7-4 offline golden-run replay doubles (TC01, TC02, TC10 recorded runs)
    into the running FastAPI app for 100% network-free defense demos.
    """
    store = GoldenReplayStore()
    replay_llm = GoldenReplayLLM(store, delay_scale=delay_scale, pinned_tc=pinned_tc)
    doubles = build_golden_tool_doubles(store, delay_scale=delay_scale)

    planner_mod.default_llm_service = replay_llm  # type: ignore[assignment]
    reflector_mod.default_llm_service = replay_llm  # type: ignore[assignment]
    synthesizer_mod.default_llm_service = replay_llm  # type: ignore[assignment]
    report_sections_mod.default_llm_service = replay_llm  # type: ignore[assignment]

    mock_qdrant = MagicMock()
    mock_qdrant.initialize = AsyncMock(return_value=None)
    mock_qdrant.close = AsyncMock(return_value=None)
    mock_qdrant.ingest_document = AsyncMock(return_value=4)
    mock_qdrant.search = AsyncMock(side_effect=doubles["qdrant_search"])

    searcher_mod.default_search_papers = doubles["search_papers"]
    searcher_mod.default_search_web = doubles["search_web"]
    reader_mod.default_read_url = doubles["read_url"]
    reader_mod.default_qdrant_service = mock_qdrant
    extractor_mod.default_qdrant_service = mock_qdrant
    extractor_mod.default_extract_key_findings = doubles["extract"]

    # Disable live external HTTP checks in offline defense mode
    settings.enable_live_citation_link_check = False

    settings.enable_neo4j = True
    neo4j_service.enabled = True
    neo4j_service.initialize = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.close = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.merge_source_node = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.merge_author_and_link = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.merge_finding_node = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.merge_concept_node = AsyncMock(return_value=None)  # type: ignore[method-assign]
    neo4j_service.link_source_discusses_concept = AsyncMock(return_value=None)  # type: ignore[method-assign]

    async def fake_get_graph(session_id: str) -> dict[str, Any]:
        return store.build_graph_payload()

    async def fake_get_node_detail(
        node_id: str,
        session_id: str | None = None,
    ) -> dict[str, Any] | None:
        graph_data = store.build_graph_payload()
        nodes = graph_data["nodes"]
        links = graph_data["links"]
        node = next((n for n in nodes if n["id"] == node_id), None)
        if not node:
            return None
        neighbors = []
        for link in links:
            if link["source"] == node_id:
                other = next((n for n in nodes if n["id"] == link["target"]), None)
                if other:
                    neighbors.append({**other, "relationship": link["type"]})
            elif link["target"] == node_id:
                other = next((n for n in nodes if n["id"] == link["source"]), None)
                if other:
                    neighbors.append({**other, "relationship": link["type"]})
        return {"enabled": True, "node": node, "neighbors": neighbors}

    neo4j_service.get_session_graph = fake_get_graph  # type: ignore[method-assign]
    neo4j_service.get_node_detail = fake_get_node_detail  # type: ignore[method-assign]

    session_runner.reset_for_tests(graph=build_research_graph(checkpointer=MemorySaver()))

    @asynccontextmanager
    async def demo_lifespan(_app: Any):
        yield

    app.router.lifespan_context = demo_lifespan

    @app.get("/api/v1/demo/golden-cases", tags=["Demo"])
    async def list_golden_cases() -> dict[str, Any]:
        """List available offline recorded golden runs (W7-4)."""
        return {"mode": "golden", "cases": store.available_cases}

    return store


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run offline demo backend (synthetic FakeLLM for E2E or recorded golden-run replay for defense)."
    )
    parser.add_argument("--host", default=os.getenv("DEMO_BACKEND_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("DEMO_BACKEND_PORT", "8000")))
    parser.add_argument(
        "--mode",
        choices=["synthetic", "golden"],
        default=os.getenv("DEMO_MODE", "synthetic"),
        help="'synthetic' for deterministic E2E tests; 'golden' for W7-4 offline replay of TC01/TC02/TC10.",
    )
    parser.add_argument(
        "--golden-tc",
        default=os.getenv("DEMO_GOLDEN_TC") or None,
        help="Optional TC ID (TC01, TC02, TC10) to pin in golden replay mode (default: auto-match query).",
    )
    parser.add_argument(
        "--delay-scale",
        type=float,
        default=float(os.getenv("DEMO_DELAY_SCALE", "1.0")),
        help="Multiplier for simulated LLM/search delays (use 0 for fastest E2E runs).",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    if args.mode == "golden":
        store = install_golden_replay_doubles(
            delay_scale=args.delay_scale,
            pinned_tc=args.golden_tc,
        )
        print(
            f"[W7-4 Offline Golden Demo] Loaded {len(store.available_cases)} recorded runs: "
            f"{[c['tc_id'] for c in store.available_cases]}"
        )
    else:
        install_demo_doubles(delay_scale=args.delay_scale)
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
