"""
Resumable Benchmark Runner for Week 6 Evaluation (W6-1, W6-2, W6-4, W6-6).

Features:
- Runs the real LangGraph research pipeline (`build_research_graph`) for TC01-TC10 x N runs
- Enforces Gemini agent provider (configurable) and records full per-run telemetry
- Atomically checkpoints progress after EVERY completed run so 429/interruption never loses work
- Exports golden run snapshots for TC01, TC02, TC10 to `backend/tests/fixtures/golden_runs/`
- Supports ablation modes (`full`, `no_reflector`, `no_citation_guard`, `no_hitl`) for W6-4
- Optionally invokes independent Claude LLM-as-a-Judge immediately or as a second pass
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.config import settings
from app.evaluation.judge import evaluate_run_with_judge
from app.evaluation.metrics import aggregate_benchmark_runs, compute_source_diversity
from app.evaluation.test_cases import (
    FIXTURES_DIR,
    GOLDEN_TC_IDS,
    BenchmarkTestCase,
    select_test_cases,
)
from app.graph.workflow import build_research_graph
from app.models.budget import SessionBudget, estimate_llm_cost_usd
from app.services.llm_service import LLMService

logger = logging.getLogger(__name__)

AblationMode = Literal["full", "no_reflector", "no_citation_guard", "no_hitl"]


def _resolve_agent_model() -> str:
    """Resolve the active agent model name across Gemini, Claude/Anthropic, and OpenAI."""
    provider = (settings.llm_provider or "gemini").strip().lower()
    if provider in ("claude", "anthropic"):
        return settings.claude_model
    if provider == "openai":
        return settings.openai_model
    return settings.gemini_model


def _existing_pdf_paths(tc: BenchmarkTestCase, fixtures_dir: Path | None) -> list[str]:
    """Resolve and verify attached PDF fixture paths synchronously."""
    return [p for p in tc.resolved_pdf_paths(fixtures_dir) if Path(p).exists()]


def _load_existing_runs(output_path: Path) -> list[dict[str, Any]]:
    """Load previously checkpointed runs from JSON if present."""
    if not output_path.exists():
        return []
    loaded = json.loads(output_path.read_text(encoding="utf-8"))
    return list(loaded.get("runs") or [])


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON atomically via temporary sibling file to prevent corruption on Ctrl+C."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, path)


def _serialize_model_list(items: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in items:
        if hasattr(item, "model_dump"):
            out.append(item.model_dump())
        elif isinstance(item, dict):
            out.append(dict(item))
    return out


def _curate_sources_for_mode(sources: list[dict[str, Any]], mode: AblationMode) -> list[str]:
    """
    HITL 2 source curation decision during automated benchmarking:
    - In `full` / `no_reflector` / `no_citation_guard`: approve all discovered sources so SRR
      measures Searcher precision honestly without artificial human cherry-picking.
    - In `no_hitl`: HITL 2 interrupt itself is disabled via config.
    """
    return [str(s.get("source_id")) for s in sources if s.get("source_id")]


async def run_single_benchmark_case(
    tc: BenchmarkTestCase,
    *,
    run_index: int,
    mode: AblationMode = "full",
    fixtures_dir: Path | None = None,
    graph: Any | None = None,
    enable_neo4j: bool = False,
    enable_live_link_check: bool = True,
    timeout_seconds: int = 300,
) -> dict[str, Any]:
    """
    Execute one full LangGraph run for a single BenchmarkTestCase and return a structured record.
    """
    session_id = f"bench_{mode}_{tc.tc_id.lower()}_r{run_index}_{uuid.uuid4().hex[:6]}"
    started_at = datetime.now(UTC).isoformat()
    t0 = time.monotonic()

    if mode == "no_reflector":
        max_loops = 1
    else:
        max_loops = 3 if tc.depth == "deep" else (2 if tc.depth == "standard" else 1)

    uploaded_files = _existing_pdf_paths(tc, fixtures_dir)
    if tc.pdf_fixtures and len(uploaded_files) != len(tc.pdf_fixtures):
        raise FileNotFoundError(
            f"{tc.tc_id} requires PDF fixture(s) {tc.pdf_fixtures} in {fixtures_dir or FIXTURES_DIR}"
        )

    initial_state: dict[str, Any] = {
        "session_id": session_id,
        "research_question": tc.query,
        "depth": tc.depth,
        "year_range": tc.year_range,
        "user_uploaded_files": uploaded_files,
        "max_loops": max_loops,
        "max_rewrites": 2,
    }

    # Temporarily align runtime feature flags for reproducible benchmark / ablation conditions
    prev_neo4j = settings.enable_neo4j
    prev_hitl2 = settings.enable_hitl_source_curation
    prev_hitl3 = settings.enable_hitl_report_review
    prev_link_check = settings.enable_live_citation_link_check

    settings.enable_neo4j = enable_neo4j
    settings.enable_live_citation_link_check = (
        False if mode == "no_citation_guard" else enable_live_link_check
    )
    if mode == "no_hitl":
        settings.enable_hitl_source_curation = False
        settings.enable_hitl_report_review = False
    else:
        settings.enable_hitl_source_curation = True
        settings.enable_hitl_report_review = True

    active_graph = graph or build_research_graph(checkpointer=MemorySaver())
    budget = SessionBudget(
        session_token_budget=settings.session_token_budget,
        max_loops=max_loops,
        max_rewrites=2,
        session_timeout_seconds=timeout_seconds,
    )
    config: dict[str, Any] = {
        "configurable": {
            "thread_id": session_id,
            "budget": budget,
            "disable_citation_guard": mode == "no_citation_guard",
        }
    }

    status = "FAILED"
    final_values: dict[str, Any] = {}
    run_errors: list[str] = []
    hitl_interrupts_seen: list[str] = []

    try:
        current_input: Any = initial_state
        guard_steps = 0
        while guard_steps < 25:
            guard_steps += 1
            async for _ in active_graph.astream(current_input, config=config):
                pass

            snapshot = active_graph.get_state(config)
            final_values = dict(snapshot.values or {})

            if not snapshot.next:
                status = str(final_values.get("status") or "COMPLETED")
                break

            tasks = snapshot.tasks or ()
            interrupt_data: dict[str, Any] = {}
            if tasks and tasks[0].interrupts:
                raw_val = tasks[0].interrupts[0].value
                if isinstance(raw_val, dict):
                    interrupt_data = raw_val

            int_type = str(interrupt_data.get("type") or "")
            hitl_interrupts_seen.append(int_type)

            if int_type == "WAITING_PLAN_APPROVAL":
                current_input = Command(resume={"action": "approve"})
            elif int_type == "WAITING_SOURCE_CURATION":
                candidate_sources = list(interrupt_data.get("sources") or [])
                approved_ids = _curate_sources_for_mode(candidate_sources, mode)
                current_input = Command(
                    resume={"action": "approve", "approved_ids": approved_ids}
                )
            elif int_type == "WAITING_REPORT_APPROVAL":
                current_input = Command(resume={"action": "approve"})
            else:
                current_input = Command(resume={"action": "approve"})
        else:
            run_errors.append("Exceeded maximum graph resume safety iterations (25).")
            status = "FAILED"

    except Exception as exc:
        logger.exception("Benchmark run failed for %s (run %d, mode=%s)", tc.tc_id, run_index, mode)
        run_errors.append(f"Unhandled exception: {exc}")
        status = "FAILED"
    finally:
        settings.enable_neo4j = prev_neo4j
        settings.enable_hitl_source_curation = prev_hitl2
        settings.enable_hitl_report_review = prev_hitl3
        settings.enable_live_citation_link_check = prev_link_check

    latency_seconds = round(time.monotonic() - t0, 2)
    finished_at = datetime.now(UTC).isoformat()

    sources_serialized = _serialize_model_list(
        list(final_values.get("sources") or final_values.get("sources_found") or [])
    )
    plan_serialized = _serialize_model_list(list(final_values.get("research_plan") or []))
    findings_serialized = _serialize_model_list(
        list(final_values.get("findings") or final_values.get("extracted_findings") or [])
    )
    raw_docs = list(final_values.get("documents") or final_values.get("documents_read") or [])

    # Store generous document excerpts (up to 8,000 chars/doc) so Judge & calibration see full evidence
    documents_excerpt = [
        {
            "source_id": doc.get("source_id"),
            "title": doc.get("title"),
            "url": doc.get("url"),
            "source_type": doc.get("source_type"),
            "fallback_abstract": bool(doc.get("fallback_abstract", False)),
            "content": str(doc.get("content") or "")[:8_000],
        }
        for doc in raw_docs
    ]

    in_tokens = int(final_values.get("input_tokens") or budget.input_tokens or 0)
    out_tokens = int(final_values.get("output_tokens") or budget.output_tokens or 0)
    total_tokens = int(final_values.get("tokens_used") or (in_tokens + out_tokens))
    raw_cost = (
        estimate_llm_cost_usd(in_tokens, out_tokens)
        if (in_tokens or out_tokens)
        else estimate_llm_cost_usd(total_tokens, 0)
    )
    estimated_cost = round(raw_cost, 6) if raw_cost is not None else None

    state_errors = list(final_values.get("errors") or [])
    all_errors = state_errors + run_errors

    report_text = str(final_values.get("final_report") or final_values.get("report") or "")
    sdi = compute_source_diversity(sources_serialized)

    return {
        "tc_id": tc.tc_id,
        "category": tc.category,
        "language": tc.language,
        "query": tc.query,
        "depth": tc.depth,
        "is_adversarial_zero_data": tc.is_adversarial_zero_data,
        "success_criteria": tc.success_criteria,
        "run_index": run_index,
        "mode": mode,
        "session_id": session_id,
        "agent_provider": settings.llm_provider,
        "agent_model": _resolve_agent_model(),
        "status": status,
        "started_at": started_at,
        "finished_at": finished_at,
        "latency_seconds": latency_seconds,
        "loop_count": int(final_values.get("loop_count") or 0),
        "max_loops": max_loops,
        "coverage_score": round(float(final_values.get("coverage_score") or 0.0), 4),
        "sub_question_scores": dict(final_values.get("sub_question_scores") or {}),
        "tokens_used": total_tokens,
        "input_tokens": in_tokens,
        "output_tokens": out_tokens,
        "estimated_cost_usd": estimated_cost,
        "sources_count": len(sources_serialized),
        "documents_count": len(raw_docs),
        "findings_count": len(findings_serialized),
        "source_diversity": sdi,
        "citation_audit": dict(final_values.get("citation_audit") or {}),
        "hitl_interrupts_seen": hitl_interrupts_seen,
        "research_plan": plan_serialized,
        "sources": sources_serialized,
        "documents_excerpt": documents_excerpt,
        "findings_excerpt": findings_serialized,
        "report": report_text,
        "errors": all_errors,
        "judge": None,
    }


def _export_golden_run_if_applicable(
    run_record: dict[str, Any],
    golden_dir: Path,
) -> None:
    """Persist golden run fixture for TC01, TC02, TC10 (W4-9 / W7-4 offline demo replay)."""
    tc_id = str(run_record.get("tc_id") or "")
    if (
        tc_id not in GOLDEN_TC_IDS
        or run_record.get("mode") != "full"
        or run_record.get("status") != "COMPLETED"
    ):
        return
    golden_path = golden_dir / f"{tc_id.lower()}_golden.json"
    if golden_path.exists():
        return
    _atomic_write_json(golden_path, run_record)
    logger.info("Saved golden run fixture: %s", golden_path)


async def run_benchmark_suite(
    *,
    output_path: Path,
    tc_ids: list[str] | None = None,
    runs_per_tc: int = 3,
    mode: AblationMode = "full",
    resume: bool = True,
    run_judge: bool = True,
    rejudge: bool = False,
    delay_between_runs: float = 3.0,
    enable_neo4j: bool = False,
    enable_live_link_check: bool = True,
    golden_dir: Path | None = None,
    fixtures_dir: Path | None = None,
    graph: Any | None = None,
    judge_llm: LLMService | None = None,
) -> dict[str, Any]:
    """
    Execute the benchmark suite with full checkpoint/resume support.

    If `output_path` already exists and `resume=True`, skips `(tc_id, run_index, mode)`
    entries that already finished with status `COMPLETED` (and evaluates them with Judge
    if `run_judge=True` and `judge` is still null).
    """
    cases = select_test_cases(tc_ids)
    active_golden_dir = golden_dir or (FIXTURES_DIR / "golden_runs")

    existing_runs: list[dict[str, Any]] = _load_existing_runs(output_path) if resume else []

    # Index existing runs by (mode, tc_id, run_index)
    run_map: dict[tuple[str, str, int], dict[str, Any]] = {}
    for rec in existing_runs:
        key = (
            str(rec.get("mode") or "full"),
            str(rec.get("tc_id") or ""),
            int(rec.get("run_index") or 1),
        )
        run_map[key] = rec

    def _save_checkpoint() -> dict[str, Any]:
        ordered_runs = [
            run_map[k]
            for k in sorted(run_map.keys(), key=lambda x: (x[0], x[1], x[2]))
        ]
        payload: dict[str, Any] = {
            "schema_version": 1,
            "generated_at": datetime.now(UTC).isoformat(),
            "mode": mode,
            "runs_per_tc": runs_per_tc,
            "agent_provider": settings.llm_provider,
            "agent_model": _resolve_agent_model(),
            "judge_model": settings.claude_judge_model if settings.claude_api_key.strip() else settings.gemini_model,
            "summary": aggregate_benchmark_runs(ordered_runs),
            "runs": ordered_runs,
        }
        _atomic_write_json(output_path, payload)
        return payload

    total_planned = len(cases) * runs_per_tc
    completed_counter = 0

    for tc in cases:
        for run_idx in range(1, runs_per_tc + 1):
            key = (mode, tc.tc_id, run_idx)
            existing = run_map.get(key)

            if existing and existing.get("status") == "COMPLETED":
                record = existing
                logger.info(
                    "[SKIP-EXEC] %s run %d/%d (mode=%s) already COMPLETED",
                    tc.tc_id,
                    run_idx,
                    runs_per_tc,
                    mode,
                )
            else:
                logger.info(
                    "[RUN %d/%d] Starting %s run %d/%d (mode=%s, depth=%s)...",
                    completed_counter + 1,
                    total_planned,
                    tc.tc_id,
                    run_idx,
                    runs_per_tc,
                    mode,
                    tc.depth,
                )
                record = await run_single_benchmark_case(
                    tc,
                    run_index=run_idx,
                    mode=mode,
                    fixtures_dir=fixtures_dir,
                    graph=graph,
                    enable_neo4j=enable_neo4j,
                    enable_live_link_check=enable_live_link_check,
                )
                run_map[key] = record
                _export_golden_run_if_applicable(record, active_golden_dir)
                _save_checkpoint()

                if delay_between_runs > 0:
                    await asyncio.sleep(delay_between_runs)

            # Judge pass (independent Claude judge) if requested and not yet scored (or --rejudge)
            if (
                run_judge
                and record.get("status") == "COMPLETED"
                and (rejudge or record.get("judge") is None)
            ):
                try:
                    logger.info(
                        "[JUDGE] Scoring %s run %d (mode=%s) with independent judge...",
                        tc.tc_id,
                        run_idx,
                        mode,
                    )
                    record["judge"] = await evaluate_run_with_judge(
                        record,
                        judge_llm=judge_llm,
                    )
                    run_map[key] = record
                    _save_checkpoint()
                except Exception as exc:
                    logger.error(
                        "[JUDGE ERROR] Failed to judge %s run %d: %s",
                        tc.tc_id,
                        run_idx,
                        exc,
                    )
                    record.setdefault("errors", []).append(f"Judge evaluation error: {exc}")
                    run_map[key] = record
                    _save_checkpoint()

            completed_counter += 1

    return _save_checkpoint()
