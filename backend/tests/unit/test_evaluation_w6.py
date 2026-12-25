"""
Offline Unit Tests for Week 6 Evaluation Suite (W6-1, W6-2, W6-4, W6-6).

All tests run strictly without network access using mocked LLM/graph dependencies.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.evaluation.judge import (
    ClaimVerdict,
    FaithfulnessJudgeOutput,
    QualityJudgeOutput,
    SourceRelevanceItem,
    SourceRelevanceJudgeOutput,
    evaluate_run_with_judge,
    export_claims_for_manual_labeling,
    score_manual_calibration,
)
from app.evaluation.metrics import (
    aggregate_benchmark_runs,
    compute_human_judge_agreement,
    compute_source_diversity,
    summarize_numeric,
)
from app.evaluation.runner import run_benchmark_suite
from app.evaluation.test_cases import BENCHMARK_TEST_CASES, FIXTURES_DIR, select_test_cases
from app.graph.nodes.planner import planner_node
from app.graph.nodes.searcher import searcher_node
from app.graph.nodes.synthesizer import synthesizer_node
from app.models.schemas import (
    ExtractedFinding,
    ResearchSubQuestion,
    SourceMetadata,
    WebSearchResult,
)
from app.prompts.planner_v2 import PlannedSubQuestion, PlannerResult
from app.services.llm_service import LLMResult
from app.tools.parse_pdf import parse_pdf
from app.tools.search_papers import ScholarRateLimitError


class _FakeJudgeLLM:
    """Offline fake LLMService matching generate_structured for judge tests."""

    provider = "claude"

    def __init__(self, responses: list[Any], model: str = "claude-sonnet-5-5") -> None:
        self._responses = list(responses)
        self._model = model
        self.calls = 0

    async def generate_structured(self, prompt: str, response_schema: Any, **kwargs: Any) -> LLMResult[Any]:
        data = self._responses[self.calls]
        self.calls += 1
        return LLMResult(data=data, input_tokens=300, output_tokens=120, total_tokens=420, model=self._model)


class _FakeSynthLLM:
    """Offline fake LLMService for synthesizer ablation test."""

    def __init__(self, text: str) -> None:
        self._text = text

    async def generate_text(self, prompt: str, **kwargs: Any) -> LLMResult[str]:
        return LLMResult(data=self._text, input_tokens=100, output_tokens=50, total_tokens=150, model="gemini-2.5-flash")


class _FakeCompiledGraph:
    """Minimal fake LangGraph with 1 interrupt and 1 completion step for runner resume testing."""

    def __init__(self) -> None:
        self.invocations = 0
        self._step_by_thread: dict[str, int] = {}

    async def astream(self, inp: Any, config: dict[str, Any]) -> Any:
        tid = config["configurable"]["thread_id"]
        step = self._step_by_thread.get(tid, 0) + 1
        self._step_by_thread[tid] = step
        if step == 1:
            self.invocations += 1
        yield {"step": step}

    def get_state(self, config: dict[str, Any]) -> Any:
        tid = config["configurable"]["thread_id"]
        step = self._step_by_thread.get(tid, 0)
        if step == 1:
            interrupt_obj = SimpleNamespace(value={"type": "WAITING_PLAN_APPROVAL", "plan": []})
            return SimpleNamespace(
                next=("plan_approval",),
                tasks=(SimpleNamespace(interrupts=(interrupt_obj,)),),
                values={"status": "WAITING_PLAN_APPROVAL"},
            )
        return SimpleNamespace(
            next=(),
            tasks=(),
            values={
                "status": "COMPLETED",
                "loop_count": 2,
                "coverage_score": 0.85,
                "input_tokens": 5000,
                "output_tokens": 1200,
                "tokens_used": 6200,
                "sources": [
                    SourceMetadata(
                        source_id="REF_1",
                        title="LangGraph Multi-Agent Comparison",
                        url="https://docs.langchain.com/langgraph",
                        source_type="webpage",
                        tier=2,
                        content_snippet="LangGraph uses stateful graphs with checkpointing.",
                    )
                ],
                "documents": [
                    {
                        "source_id": "REF_1",
                        "title": "LangGraph Multi-Agent Comparison",
                        "url": "https://docs.langchain.com/langgraph",
                        "source_type": "webpage",
                        "content": "LangGraph uses stateful graphs with checkpointing and cycles.",
                    }
                ],
                "findings": [
                    ExtractedFinding(
                        claim="LangGraph supports cyclic stateful workflows.",
                        evidence="LangGraph uses stateful graphs with checkpointing and cycles.",
                        source_ids=["REF_1"],
                        confidence_score=0.95,
                    )
                ],
                "citation_audit": {"citation_validity_rate": 1.0, "is_valid": True},
                "final_report": "# Survey\n\nLangGraph supports cyclic stateful workflows [^REF_1].",
                "errors": [],
            },
        )


def test_benchmark_suite_and_pdf_fixtures_valid() -> None:
    assert len(BENCHMARK_TEST_CASES) == 10
    tc_ids = [tc.tc_id for tc in BENCHMARK_TEST_CASES]
    assert tc_ids == [f"TC{i:02d}" for i in range(1, 11)]

    # Verify TC07 and TC09 PDF fixtures exist and parse cleanly with tables preserved
    tc07 = select_test_cases(["TC07"])[0]
    tc09 = select_test_cases(["TC09"])[0]
    p7 = Path(tc07.resolved_pdf_paths(FIXTURES_DIR)[0])
    p9 = Path(tc09.resolved_pdf_paths(FIXTURES_DIR)[0])
    assert p7.exists() and p9.exists()

    parsed7 = parse_pdf(str(p7))
    parsed9 = parse_pdf(str(p9))
    assert not parsed7.is_scanned
    assert "74.8" in parsed7.full_text and "AHG-RAG" in parsed7.full_text
    assert not parsed9.is_scanned
    assert "4,820.5" in parsed9.full_text and "4.80 TB/s" in parsed9.full_text and "144 GB HBM3e" in parsed9.full_text


def test_metrics_diversity_and_agreement_math() -> None:
    sdi = compute_source_diversity(
        [
            {"source_type": "paper", "url": "https://arxiv.org/abs/1706.03762"},
            {"source_type": "webpage", "url": "https://docs.langchain.com/langgraph"},
            {"source_type": "uploaded_pdf", "url": None},
        ]
    )
    assert sdi["unique_domains"] == 3
    assert sdi["passes_diversity_rule"] is True

    stats = summarize_numeric([10.0, 20.0, 30.0, 40.0])
    assert stats["mean"] == 25.0
    assert stats["p50"] == 25.0
    assert stats["max"] == 40.0

    # 8 TP, 2 TN, 1 FP, 1 FN -> agreement = 10/12 = 0.8333, kappa = (10/12 - p_e)/(1 - p_e)
    pairs = [(1, 1)] * 8 + [(0, 0)] * 2 + [(0, 1)] * 1 + [(1, 0)] * 1
    agreement = compute_human_judge_agreement(pairs)
    assert agreement["n_items"] == 12
    assert agreement["raw_agreement"] == pytest.approx(0.8333, abs=1e-4)
    assert agreement["cohens_kappa"] == pytest.approx(0.5556, abs=1e-4)
    assert agreement["confusion_matrix"] == {"tp": 8, "fp": 1, "fn": 1, "tn": 2}


def _apply_simulated_human_labels(csv_path: Path, key_path: Path) -> None:
    """Fill `human_label` column from blind key synchronously for calibration unit test."""
    blind_key = json.loads(key_path.read_text(encoding="utf-8"))
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        row["human_label"] = str(blind_key[row["claim_id"]]["judge_label"])
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


@pytest.mark.asyncio
async def test_judge_and_manual_calibration_roundtrip(tmp_path: Path) -> None:
    fake_judge = _FakeJudgeLLM(
        [
            FaithfulnessJudgeOutput(
                claims=[
                    ClaimVerdict(
                        claim="LangGraph supports cyclic workflows.",
                        citation_tags=["REF_1"],
                        supported=True,
                        rationale="Explicitly stated in REF_1.",
                    ),
                    ClaimVerdict(
                        claim="LangGraph runs 100x faster than Rust.",
                        citation_tags=["REF_1"],
                        supported=False,
                        rationale="Not present in retrieved documents.",
                    ),
                ],
                summary="1 of 2 claims grounded.",
            ),
            SourceRelevanceJudgeOutput(
                verdicts=[
                    SourceRelevanceItem(source_id="REF_1", relevant=True, rationale="Direct docs."),
                    SourceRelevanceItem(source_id="REF_2", relevant=False, rationale="Off-topic."),
                ]
            ),
            QualityJudgeOutput(
                coherence_score=4.5,
                completeness_score=4.0,
                plan_quality_score=4.5,
                proper_abstention=True,
                rationale="Well structured.",
            ),
        ]
    )

    run_record: dict[str, Any] = {
        "tc_id": "TC01",
        "run_index": 1,
        "status": "COMPLETED",
        "query": "Compare LangGraph and CrewAI",
        "is_adversarial_zero_data": False,
        "success_criteria": "Compare routing and state.",
        "latency_seconds": 42.5,
        "tokens_used": 6200,
        "estimated_cost_usd": 0.0045,
        "loop_count": 2,
        "coverage_score": 0.85,
        "citation_audit": {"citation_validity_rate": 1.0},
        "research_plan": [{"id": "sq_1", "question": "LangGraph routing", "target_source": "web"}],
        "sources": [
            {"source_id": "REF_1", "title": "LangGraph Docs", "source_type": "webpage", "content_snippet": "Cyclic workflows."},
            {"source_id": "REF_2", "title": "Cooking Blog", "source_type": "webpage", "content_snippet": "Pasta recipe."},
        ],
        "documents_excerpt": [
            {"source_id": "REF_1", "title": "LangGraph Docs", "content": "LangGraph supports cyclic workflows."}
        ],
        "report": "LangGraph supports cyclic workflows [^REF_1]. LangGraph runs 100x faster than Rust [^REF_1].",
    }

    judge_out = await evaluate_run_with_judge(run_record, judge_llm=fake_judge)  # type: ignore[arg-type]
    assert judge_out["judge_provider"] == "claude"
    assert judge_out["faithfulness_score"] == 0.5
    assert judge_out["srr"] == 0.5
    assert judge_out["coherence_score"] == 4.5
    run_record["judge"] = judge_out

    agg = aggregate_benchmark_runs([run_record])
    assert agg["completed_runs"] == 1
    assert agg["overall"]["faithfulness_score"]["mean"] == 0.5
    assert agg["overall"]["srr"]["mean"] == 0.5

    # Export blinded CSV and simulate human labeling matching Claude 100%
    cal_dir = tmp_path / "cal"
    exported = export_claims_for_manual_labeling([run_record], output_dir=cal_dir, target_count=10)
    assert exported["exported_count"] == 2

    csv_path = Path(exported["csv_path"])
    key_path = Path(exported["key_path"])
    _apply_simulated_human_labels(csv_path, key_path)

    scored = score_manual_calibration(csv_path, key_path)
    assert scored["n_items"] == 2
    assert scored["raw_agreement"] == 1.0
    assert scored["cohens_kappa"] == 1.0
    assert scored["disagreements"] == []


@pytest.mark.asyncio
async def test_runner_checkpoint_resume_and_golden_export(tmp_path: Path) -> None:
    fake_graph = _FakeCompiledGraph()
    out_json = tmp_path / "benchmark_results.json"
    golden_dir = tmp_path / "golden_runs"

    # First run: executes TC01 x 1 without judge
    res1 = await run_benchmark_suite(
        output_path=out_json,
        tc_ids=["TC01"],
        runs_per_tc=1,
        mode="full",
        resume=True,
        run_judge=False,
        delay_between_runs=0.0,
        golden_dir=golden_dir,
        graph=fake_graph,
    )
    assert fake_graph.invocations == 1
    assert res1["summary"]["completed_runs"] == 1
    assert (golden_dir / "tc01_golden.json").exists()

    # Second run with resume=True + judge enabled: MUST skip graph execution and only run judge
    fake_judge = _FakeJudgeLLM(
        [
            FaithfulnessJudgeOutput(
                claims=[ClaimVerdict(claim="Cyclic workflows", citation_tags=["REF_1"], supported=True, rationale="OK")],
                summary="Grounded",
            ),
            SourceRelevanceJudgeOutput(
                verdicts=[SourceRelevanceItem(source_id="REF_1", relevant=True, rationale="Relevant")]
            ),
            QualityJudgeOutput(
                coherence_score=4.8,
                completeness_score=4.5,
                plan_quality_score=4.5,
                proper_abstention=True,
                rationale="Good",
            ),
        ]
    )
    res2 = await run_benchmark_suite(
        output_path=out_json,
        tc_ids=["TC01"],
        runs_per_tc=1,
        mode="full",
        resume=True,
        run_judge=True,
        delay_between_runs=0.0,
        golden_dir=golden_dir,
        graph=fake_graph,
        judge_llm=fake_judge,  # type: ignore[arg-type]
    )
    assert fake_graph.invocations == 1  # Did NOT re-run graph!
    assert res2["runs"][0]["judge"]["faithfulness_score"] == 1.0
    assert res2["summary"]["overall"]["faithfulness_score"]["mean"] == 1.0


@pytest.mark.asyncio
async def test_synthesizer_ablation_disable_citation_guard() -> None:
    raw = "Model X achieved 99% accuracy in 2025 [^REF_999]. Valid claim [^REF_1]."
    fake_llm = _FakeSynthLLM(raw)
    sources = [SourceMetadata(source_id="REF_1", title="Real Paper", source_type="paper", url="https://arxiv.org/abs/1")]
    state: dict[str, Any] = {
        "research_question": "Test",
        "sources": sources,
        "findings": [
            ExtractedFinding(
                claim="Valid claim",
                evidence="Valid",
                source_ids=["REF_1"],
                confidence_score=0.9,
            )
        ],
    }

    # Default (guard enabled): strips hallucinated [^REF_999]
    res_guarded = await synthesizer_node(state, llm=fake_llm, verify_links=False)  # type: ignore[arg-type]
    assert "[^REF_999]" not in res_guarded["report"]

    # Ablation (guard disabled via config): preserves raw report for W6-4 measurement
    res_ablation = await synthesizer_node(
        state,
        config={"configurable": {"disable_citation_guard": True}},
        llm=fake_llm,  # type: ignore[arg-type]
        verify_links=False,
    )
    assert "[^REF_999]" in res_ablation["report"]


@pytest.mark.asyncio
async def test_planner_v2_includes_pdf_preview_context() -> None:
    captured_prompts: list[str] = []

    class _CapturePlannerLLM:
        async def generate_structured(self, prompt: str, response_schema: Any, **kwargs: Any) -> LLMResult[Any]:
            captured_prompts.append(prompt)
            return LLMResult(
                data=PlannerResult(
                    domain="NLP / RAG",
                    constraints=[],
                    sub_questions=[
                        PlannedSubQuestion(id="sq_1", question="Self-RAG CRAG Adaptive-RAG comparison", target_source="academic", rationale="r1"),
                        PlannedSubQuestion(id="sq_2", question="GraphRAG HotpotQA PubMedQA benchmark", target_source="web", rationale="r2"),
                        PlannedSubQuestion(id="sq_3", question="RAG evidence verification faithfulness", target_source="web", rationale="r3"),
                    ],
                ),
                input_tokens=400,
                output_tokens=150,
                total_tokens=550,
                model="gemini-2.5-flash",
            )

    pdf_path = str((FIXTURES_DIR / "tc07_rag_draft.pdf").resolve())
    res = await planner_node(
        {
            "research_question": "Evaluate novelty of attached RAG PDF",
            "user_uploaded_files": [pdf_path],
        },
        llm=_CapturePlannerLLM(),  # type: ignore[arg-type]
    )
    assert res["status"] == "WAITING_PLAN_APPROVAL"
    assert len(captured_prompts) == 1
    assert "AHG-RAG" in captured_prompts[0]
    assert "ATTACHED_DOCUMENT_PREVIEW_DATA" in captured_prompts[0]


@pytest.mark.asyncio
async def test_searcher_academic_fallback_on_429() -> None:
    async def _rate_limited_scholar(**kwargs: Any) -> list[Any]:
        raise ScholarRateLimitError("429 Too Many Requests")

    fallback_queries: list[str] = []

    async def _fake_web(query: str, max_results: int = 5) -> list[WebSearchResult]:
        fallback_queries.append(query)
        return [
            WebSearchResult(
                title="Attention Is All You Need",
                url="https://arxiv.org/abs/1706.03762",
                content_snippet="Transformer architecture with multi-head self-attention.",
                relevance_score=0.95,
            )
        ]

    res = await searcher_node(
        {
            "loop_count": 0,
            "research_plan": [
                ResearchSubQuestion(
                    id="sq_1",
                    question="Transformer multi-head attention Vaswani",
                    target_source="academic",
                    status="pending",
                )
            ],
        },
        search_papers_fn=_rate_limited_scholar,
        search_web_fn=_fake_web,
        enable_academic_web_fallback=True,
    )
    assert len(fallback_queries) == 1
    assert "paper arxiv" in fallback_queries[0]
    assert len(res["sources"]) == 1
    assert res["sources"][0].url == "https://arxiv.org/abs/1706.03762"
    assert res["sources"][0].tier == 1
    assert any("429" in e for e in res["errors"])


@pytest.mark.asyncio
async def test_embedding_service_sqlite_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import app.tools.cache as cache_mod
    from app.services.embedding_service import EmbeddingService

    monkeypatch.setattr(cache_mod, "_EMBEDDING_CACHE_DB", tmp_path / "emb_test.sqlite")

    call_count = 0

    class _FakeModels:
        def embed_content(self, model: str, contents: Any, config: Any) -> Any:
            nonlocal call_count
            call_count += 1
            items = [contents] if isinstance(contents, str) else list(contents)
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=[0.1] * 8) for _ in items]
            )

    fake_client = SimpleNamespace(models=_FakeModels())
    svc = EmbeddingService(client=fake_client, model="gemini-embedding-001", dimension=8, use_cache=True)  # type: ignore[arg-type]

    # First call: computes 2 chunks via API
    v1 = await svc.embed_texts(["chunk A", "chunk B"])
    assert len(v1) == 2 and call_count == 1

    # Second call with 1 repeated chunk + 1 new chunk: only embeds the 1 missing chunk
    v2 = await svc.embed_texts(["chunk A", "chunk C"])
    assert len(v2) == 2 and call_count == 2

    # Third call with all cached chunks: 0 API calls!
    v3 = await svc.embed_texts(["chunk A", "chunk B", "chunk C"])
    assert len(v3) == 3 and call_count == 2


def test_runner_model_resolution_and_provider_cost_estimation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.config import settings
    from app.evaluation.runner import _resolve_agent_model
    from app.models.budget import estimate_llm_cost_usd

    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_model", "gemini-2.5-flash")
    assert _resolve_agent_model() == "gemini-2.5-flash"
    assert estimate_llm_cost_usd(1_000_000, 1_000_000) == pytest.approx(2.80, abs=1e-6)

    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "openai_model", "gpt-6-luna")
    assert _resolve_agent_model() == "gpt-6-luna"
    assert estimate_llm_cost_usd(1_000_000, 1_000_000) == pytest.approx(0.60, abs=1e-6)

    monkeypatch.setattr(settings, "openai_model", "custom-unknown-model")
    assert estimate_llm_cost_usd(100_000, 50_000) is None

    monkeypatch.setattr(settings, "llm_provider", "claude")
    monkeypatch.setattr(settings, "claude_model", "claude-haiku-5-5")
    assert _resolve_agent_model() == "claude-haiku-5-5"
    assert estimate_llm_cost_usd(100_000, 50_000) is None


@pytest.mark.asyncio
async def test_runner_passes_real_session_budget_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.evaluation.runner import run_single_benchmark_case

    captured_budgets: list[Any] = []

    class _BudgetCaptureGraph:
        async def astream(self, inp: Any, config: dict[str, Any]) -> Any:
            captured_budgets.append(config["configurable"]["budget"])
            yield {"step": 1}

        def get_state(self, config: dict[str, Any]) -> Any:
            return SimpleNamespace(next=(), tasks=(), values={"status": "COMPLETED", "errors": []})

    await run_single_benchmark_case(
        select_test_cases(["TC01"])[0],
        run_index=1,
        graph=_BudgetCaptureGraph(),
        timeout_seconds=77,
    )
    assert len(captured_budgets) == 1
    assert captured_budgets[0].session_timeout_seconds == 77


