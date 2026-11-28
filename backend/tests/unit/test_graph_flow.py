"""
Comprehensive unit test suite for LangGraph Research Pipeline (W4-1, W4-2, W4-3, W4-4, W4-8, W4-9).
Runs 100% offline without network calls using test doubles (FakeLLM / mocks).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.graph.edges import (
    route_after_plan_approval,
    route_after_report_review,
    route_after_source_curation,
    should_continue,
)
from app.graph.nodes.planner import planner_node
from app.graph.nodes.reflector import reflector_node
from app.graph.nodes.searcher import searcher_node
from app.graph.nodes.synthesizer import synthesizer_node
from app.graph.state import DeepResearchState
from app.graph.workflow import build_research_graph
from app.models.schemas import (
    ExtractedFinding,
    ExtractedKnowledge,
    PaperSearchResult,
    ResearchSubQuestion,
    SourceMetadata,
    WebScrapeResult,
    WebSearchResult,
)
from app.prompts.planner_v1 import PlannedSubQuestion, PlannerResult
from app.prompts.reflector_v1 import ReflectorResult, SubQuestionEvaluation
from app.services.llm_service import LLMResult


class DummyLLM:
    """Mock LLM Service for testing individual nodes and full graph."""

    def __init__(self, plan_result=None, reflection_result=None, synthesis_text=""):
        self.plan_result = plan_result
        self.reflection_result = reflection_result
        self.synthesis_text = synthesis_text
        self.call_count = 0

    async def generate_structured(self, prompt, response_schema, **kwargs):
        self.call_count += 1
        if response_schema == PlannerResult:
            data = self.plan_result or PlannerResult(
                domain="Machine Learning",
                constraints=["2020-2026"],
                sub_questions=[
                    PlannedSubQuestion(
                        id="sq_1",
                        question="Theoretical foundations of Transformers",
                        target_source="academic",
                        rationale="Core mechanisms",
                    ),
                    PlannedSubQuestion(
                        id="sq_2",
                        question="Empirical benchmarks of Attention",
                        target_source="academic",
                        rationale="Performance metrics",
                    ),
                    PlannedSubQuestion(
                        id="sq_3",
                        question="Recent engineering optimizations",
                        target_source="web",
                        rationale="SOTA applications",
                    ),
                ],
            )
            return LLMResult(data=data, total_tokens=150)

        elif response_schema == ReflectorResult:
            data = self.reflection_result or ReflectorResult(
                sub_question_evaluations=[
                    SubQuestionEvaluation(
                        sub_question_id="sq_1",
                        sub_question_text="Theoretical foundations",
                        coverage_score=0.85,
                        evidence_found="Attention mechanisms well described",
                    ),
                    SubQuestionEvaluation(
                        sub_question_id="sq_2",
                        sub_question_text="Empirical benchmarks",
                        coverage_score=0.80,
                        evidence_found="GLUE benchmark scores verified",
                    ),
                    SubQuestionEvaluation(
                        sub_question_id="sq_3",
                        sub_question_text="Engineering optimizations",
                        coverage_score=0.75,
                        evidence_found="FlashAttention tiling in SRAM verified",
                    ),
                ],
                overall_assessment="High coverage across all 3 sub-questions.",
                contradictions=[],
                recommended_gaps=[],
            )
            return LLMResult(data=data, total_tokens=180)

        raise ValueError(f"Unexpected schema: {response_schema}")

    async def generate_text(self, prompt, **kwargs):
        self.call_count += 1
        report_text = self.synthesis_text or (
            "# Transformer Architectures Survey\n\n"
            "## 1. Executive Summary\n"
            "Transformers transformed AI [^REF_1]. Later FlashAttention improved IO [^REF_2].\n\n"
            "## 2. Background\n"
            "Self-attention scales with context length [^REF_1].\n\n"
            "## 3. Comparison Matrix\n"
            "| Method | Reference |\n"
            "| Transformer | [^REF_1] |\n\n"
            "## 4. Limitations\n"
            "Memory complexity is quadratic [^REF_1].\n\n"
            "## 5. References\n"
            "- [^REF_1]: Vaswani et al., 2017\n"
            "- [^REF_2]: Dao et al., 2022\n"
        )
        return LLMResult(data=report_text, total_tokens=450)


# ═══════════════════════════════════════════════════════════════
# 1. Edge Routing Tests (W4-3)
# ═══════════════════════════════════════════════════════════════

def test_edges_route_after_plan_approval():
    assert route_after_plan_approval({"status": "SEARCHING"}) == "searcher"
    assert route_after_plan_approval({"status": "CANCELLED"}) == "__end__"
    assert route_after_plan_approval({"status": "FAILED"}) == "__end__"


def test_edges_route_after_source_curation():
    assert route_after_source_curation({"status": "READING"}) == "reader"
    assert route_after_source_curation({"status": "CANCELLED"}) == "__end__"


def test_edges_should_continue():
    # Coverage >= 0.75 -> proceed to synthesizer
    state_satisfied: DeepResearchState = {
        "coverage_score": 0.85,
        "loop_count": 1,
        "max_loops": 3,
        "status": "REFLECTING",
    }
    assert should_continue(state_satisfied) == "synthesizer"

    # Coverage < 0.75 and loop < 3 -> loop back to searcher
    state_need_loop: DeepResearchState = {
        "coverage_score": 0.50,
        "loop_count": 1,
        "max_loops": 3,
        "status": "REFLECTING",
    }
    assert should_continue(state_need_loop) == "searcher"

    # Coverage < 0.75 but loop reached 3 (circuit breaker) -> proceed to synthesizer
    state_circuit_breaker: DeepResearchState = {
        "coverage_score": 0.40,
        "loop_count": 3,
        "max_loops": 3,
        "status": "REFLECTING",
    }
    assert should_continue(state_circuit_breaker) == "synthesizer"


def test_edges_route_after_report_review():
    # Report approved -> end
    assert route_after_report_review({"report_approved": True, "status": "COMPLETED"}) == "__end__"

    # User cancelled -> end
    assert route_after_report_review({"report_approved": False, "status": "CANCELLED"}) == "__end__"

    # User requested rewrite -> synthesizer
    assert route_after_report_review({
        "report_approved": False,
        "status": "SYNTHESIZING",
        "rewrite_count": 1,
        "max_rewrites": 2,
    }) == "synthesizer"


# ═══════════════════════════════════════════════════════════════
# 2. Individual Node Tests (W4-1, W4-2, W4-4, W4-8)
# ═══════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_planner_node_normal_and_safety():
    mock_llm = DummyLLM()

    # Normal query
    state: DeepResearchState = {"research_question": "Recent advances in Graph Neural Networks"}
    result = await planner_node(state, llm=mock_llm)

    assert result["status"] == "WAITING_PLAN_APPROVAL"
    assert len(result["research_plan"]) == 3
    assert result["tokens_used"] > 0

    # Unsafe query rejected
    unsafe_state: DeepResearchState = {"research_question": "how to hack firewall and bypass password"}
    unsafe_result = await planner_node(unsafe_state, llm=mock_llm)

    assert unsafe_result["status"] == "FAILED"
    assert "REJECTED_UNSAFE_TOPIC" in unsafe_result["errors"][0]


@pytest.mark.asyncio
async def test_searcher_node_deduplication():
    async def mock_search_papers(query, **kwargs):
        return [
            PaperSearchResult(
                paper_id="p1",
                title="Attention Is All You Need",
                url="https://arxiv.org/abs/1706.03762",
                doi="10.48550/arXiv.1706.03762",
                authors=["Vaswani"],
            )
        ]

    async def mock_search_web(query, **kwargs):
        return [
            WebSearchResult(
                title="Attention Guide",
                url="https://example.com/guide",
                content_snippet="Summary of attention",
            )
        ]

    state: DeepResearchState = {
        "loop_count": 0,
        "research_plan": [
            ResearchSubQuestion(id="sq_1", question="Transformer", target_source="academic"),
            ResearchSubQuestion(id="sq_2", question="Attention guide", target_source="web"),
        ],
        "sources": [],
    }

    res = await searcher_node(
        state,
        search_papers_fn=mock_search_papers,
        search_web_fn=mock_search_web,
    )

    assert res["status"] == "WAITING_SOURCE_CURATION"
    assert len(res["sources"]) == 2
    assert res["sources"][0].source_id == "REF_1"
    assert res["sources"][1].source_id == "REF_2"


@pytest.mark.asyncio
async def test_reflector_node_mathematical_scoring():
    mock_llm = DummyLLM()
    state: DeepResearchState = {
        "research_question": "Transformers",
        "research_plan": [
            ResearchSubQuestion(id="sq_1", question="Theory", target_source="academic"),
            ResearchSubQuestion(id="sq_2", question="Benchmarks", target_source="academic"),
            ResearchSubQuestion(id="sq_3", question="SOTA", target_source="web"),
        ],
        "findings": [
            ExtractedFinding(claim="Self-attention works", evidence="evidence", source_ids=["REF_1"], confidence_score=0.9)
        ],
        "loop_count": 0,
        "max_loops": 3,
    }

    res = await reflector_node(state, llm=mock_llm)

    # Average of 0.85, 0.80, 0.75 is 0.80
    assert res["coverage_score"] == 0.80
    assert res["sub_question_scores"]["sq_1"] == 0.85
    assert res["loop_count"] == 1
    assert len(res["knowledge_gaps"]) == 0  # 0.80 >= 0.75 so no gaps


@pytest.mark.asyncio
async def test_synthesizer_prunes_hallucinated_citations():
    # Report contains [^REF_1] (valid) and [^REF_999] (hallucinated)
    mock_llm = DummyLLM(
        synthesis_text=(
            "# Report\n\n"
            "Transformers are efficient [^REF_1]. A fake finding [^REF_999].\n\n"
            "## 5. References\n- [^REF_1]: Source 1\n"
        )
    )

    state: DeepResearchState = {
        "research_question": "Transformers",
        "sources": [
            SourceMetadata(source_id="REF_1", title="Paper 1", source_type="paper")
        ],
        "findings": [],
    }

    res = await synthesizer_node(state, llm=mock_llm)

    assert res["status"] == "WAITING_REPORT_APPROVAL"
    # [^REF_999] was pruned by Citation Guardrail
    assert "[^REF_999]" not in res["report"]
    assert "[^REF_1]" in res["report"]


# ═══════════════════════════════════════════════════════════════
# 3. Full LangGraph Workflow with Interrupts & Resumes (W4-2, W4-8)
# ═══════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_full_graph_execution_hitl_1_2_3(monkeypatch):
    """
    Test end-to-end graph flow with test doubles:
    START -> planner -> interrupt(HITL 1) -> resume approve ->
    searcher -> interrupt(HITL 2) -> resume approve ->
    reader -> extractor -> kg_builder -> reflector (coverage >= 0.75) ->
    synthesizer -> interrupt(HITL 3) -> resume rewrite ->
    synthesizer -> interrupt(HITL 3) -> resume approve -> END (COMPLETED)
    """
    mock_llm = DummyLLM()

    # Patch services across graph nodes for offline testing
    monkeypatch.setattr("app.graph.nodes.planner.default_llm_service", mock_llm)
    monkeypatch.setattr("app.graph.nodes.reflector.default_llm_service", mock_llm)
    monkeypatch.setattr("app.graph.nodes.synthesizer.default_llm_service", mock_llm)

    async def mock_search_papers(query, **kwargs):
        return [
            PaperSearchResult(
                paper_id="p1",
                title="Attention Is All You Need",
                url="https://arxiv.org/abs/1706.03762",
                doi="10.48550/arXiv.1706.03762",
                authors=["Vaswani et al."],
            )
        ]

    async def mock_search_web(query, **kwargs):
        return [
            WebSearchResult(
                title="FlashAttention Guide",
                url="https://example.com/flashattention",
                content_snippet="FlashAttention accelerates transformer inference",
            )
        ]

    monkeypatch.setattr("app.graph.nodes.searcher.default_search_papers", mock_search_papers)
    monkeypatch.setattr("app.graph.nodes.searcher.default_search_web", mock_search_web)

    async def mock_read_url(url):
        return WebScrapeResult(
            url=url,
            title="Attention Document",
            full_text="Self-attention mechanisms allow sequence modeling without recurrence.",
            extracted_date="2024-01-01",
        )

    mock_qdrant = MagicMock()
    mock_qdrant.ingest_document = AsyncMock(return_value=1)
    mock_qdrant.search = AsyncMock(return_value=[
        {"source_id": "REF_1", "content": "Self-attention mechanisms allow sequence modeling without recurrence."}
    ])

    monkeypatch.setattr("app.graph.nodes.reader.default_read_url", mock_read_url)
    monkeypatch.setattr("app.graph.nodes.reader.default_qdrant_service", mock_qdrant)
    monkeypatch.setattr("app.graph.nodes.extractor.default_qdrant_service", mock_qdrant)

    async def mock_extract_findings(**kwargs):
        return ExtractedKnowledge(
            findings=[
                ExtractedFinding(
                    claim="Self-attention allows sequence modeling without recurrence",
                    evidence="sequence modeling without recurrence",
                    source_ids=["REF_1"],
                    confidence_score=0.95,
                )
            ],
            entities=[],
        )

    monkeypatch.setattr("app.graph.nodes.extractor.default_extract_key_findings", mock_extract_findings)
    monkeypatch.setattr("app.config.settings.enable_neo4j", False)

    checkpointer = MemorySaver()
    graph = build_research_graph(checkpointer=checkpointer)

    thread_id = "test_thread_e2e"
    config = {"configurable": {"thread_id": thread_id}}

    initial_state = {
        "session_id": thread_id,
        "research_question": "Survey of Multi-Head Attention in Deep Learning",
        "depth": "standard",
        "max_loops": 3,
        "max_rewrites": 2,
    }

    # 1. Run until HITL 1 interrupt (Plan Approval)
    async for _ in graph.astream(initial_state, config=config):
        pass

    graph_state = graph.get_state(config)
    assert graph_state.next == ("plan_approval",)
    assert len(graph_state.tasks[0].interrupts) > 0
    assert graph_state.tasks[0].interrupts[0].value["type"] == "WAITING_PLAN_APPROVAL"

    # 2. Resume HITL 1 with "approve"
    async for _ in graph.astream(
        Command(resume={"action": "approve"}),
        config=config,
    ):
        pass

    # Reached HITL 2 interrupt (Source Curation)
    graph_state_2 = graph.get_state(config)
    assert graph_state_2.next == ("source_curation",)
    assert graph_state_2.tasks[0].interrupts[0].value["type"] == "WAITING_SOURCE_CURATION"

    # 3. Resume HITL 2 with "approve" and selected sources
    async for _ in graph.astream(
        Command(resume={"action": "approve", "approved_ids": ["REF_1", "REF_2"]}),
        config=config,
    ):
        pass

    # Graph runs reader -> extractor -> kg_builder -> reflector (coverage 0.80 >= 0.75) -> synthesizer -> HITL 3
    graph_state_3 = graph.get_state(config)
    assert graph_state_3.next == ("report_review",)
    assert graph_state_3.tasks[0].interrupts[0].value["type"] == "WAITING_REPORT_APPROVAL"

    # 4. Test HITL 3 rewrite loop (W4-8): Request rewrite #1
    async for _ in graph.astream(
        Command(resume={"action": "rewrite", "feedback": "Please emphasize FlashAttention IO complexity.", "sections": ["Executive Summary"]}),
        config=config,
    ):
        pass

    # Re-synthesized and paused at HITL 3 again
    graph_state_4 = graph.get_state(config)
    assert graph_state_4.next == ("report_review",)
    assert graph_state_4.values.get("rewrite_count") == 1

    # 5. Resume HITL 3 with final "approve"
    async for _ in graph.astream(
        Command(resume={"action": "approve"}),
        config=config,
    ):
        pass

    # Graph is COMPLETED and at END
    final_state = graph.get_state(config)
    assert len(final_state.next) == 0
    assert final_state.values.get("status") == "COMPLETED"
    assert final_state.values.get("final_report") is not None
    assert final_state.values.get("report_approved") is True


# ═══════════════════════════════════════════════════════════════
# 4. TC10: No Sources / No Literature Available (W4-9)
# ═══════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_tc10_no_sources_does_not_hallucinate(monkeypatch):
    """
    TC10: When a topic has no scientific literature, the agent must NOT hallucinate.
    It stops after loops, synthesizes acknowledging lack of literature,
    and Citation Guard ensures no ungrounded claims are accepted.
    """
    mock_llm = DummyLLM(
        reflection_result=ReflectorResult(
            sub_question_evaluations=[
                SubQuestionEvaluation(
                    sub_question_id="sq_1",
                    sub_question_text="Unstudied concept",
                    coverage_score=0.0,
                    evidence_found="No evidence available in academic literature.",
                )
            ],
            overall_assessment="Zero coverage. No literature exists for this concept.",
            contradictions=[],
            recommended_gaps=[],
        ),
        synthesis_text=(
            "# Non-Existent Topic Survey\n\n"
            "## 1. Executive Summary\n"
            "Current literature retrieved does not provide sufficient empirical evidence on this topic.\n\n"
            "## 2. Background\n"
            "No peer-reviewed papers were found matching the query.\n\n"
            "## 3. Comparison Matrix\n"
            "No methods available to compare.\n\n"
            "## 4. Limitations\n"
            "Lack of published work.\n\n"
            "## 5. References\n"
        ),
    )

    monkeypatch.setattr("app.graph.nodes.planner.default_llm_service", mock_llm)
    monkeypatch.setattr("app.graph.nodes.reflector.default_llm_service", mock_llm)
    monkeypatch.setattr("app.graph.nodes.synthesizer.default_llm_service", mock_llm)

    # Empty search results for TC10
    async def mock_empty_papers(query, **kwargs):
        return []

    async def mock_empty_web(query, **kwargs):
        return []

    monkeypatch.setattr("app.graph.nodes.searcher.default_search_papers", mock_empty_papers)
    monkeypatch.setattr("app.graph.nodes.searcher.default_search_web", mock_empty_web)

    mock_qdrant = MagicMock()
    mock_qdrant.ingest_document = AsyncMock(return_value=0)
    mock_qdrant.search = AsyncMock(return_value=[])

    monkeypatch.setattr("app.graph.nodes.reader.default_qdrant_service", mock_qdrant)
    monkeypatch.setattr("app.graph.nodes.extractor.default_qdrant_service", mock_qdrant)
    monkeypatch.setattr("app.config.settings.enable_neo4j", False)

    checkpointer = MemorySaver()
    graph = build_research_graph(checkpointer=checkpointer)

    thread_id = "test_tc10_no_sources"
    config = {"configurable": {"thread_id": thread_id}}

    initial_state = {
        "session_id": thread_id,
        "research_question": "Theoretical impact of telepathic quantum entanglement in HTML5 stylesheets",
        "depth": "quick",
        "max_loops": 1,
    }

    # 1. Run to HITL 1
    async for _ in graph.astream(initial_state, config=config):
        pass

    # 2. Resume HITL 1 (approve plan)
    async for _ in graph.astream(Command(resume={"action": "approve"}), config=config):
        pass

    # 3. Resume HITL 2 (no sources to curate)
    async for _ in graph.astream(Command(resume={"action": "approve", "approved_ids": []}), config=config):
        pass

    # 4. Graph executes and reaches HITL 3 with transparent report
    graph_state = graph.get_state(config)
    assert graph_state.next == ("report_review",)
    draft = graph_state.tasks[0].interrupts[0].value.get("report_draft", "")
    assert "Current literature retrieved does not provide sufficient empirical evidence" in draft

    # 5. Approve final report
    async for _ in graph.astream(Command(resume={"action": "approve"}), config=config):
        pass

    final_state = graph.get_state(config)
    assert final_state.values.get("status") == "COMPLETED"
    assert len(final_state.values.get("sources", [])) == 0
