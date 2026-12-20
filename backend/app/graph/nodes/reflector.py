"""
Node 6: Reflector & Gap Analyzer
Evaluates research coverage per sub-question with structured scoring,
computes aggregate mathematical coverage_score, logs knowledge gaps, and manages loop iteration.

Spec compliance:
- docs/spec/00_overview.md (Coverage Score >= 0.75, loop < 3)
- docs/spec/01_use_cases.md (UC-06)
- docs/plan.md (W4-4)
"""

import logging
from typing import Any

from langchain_core.runnables import RunnableConfig

from app.graph.state import DeepResearchState
from app.models.budget import BudgetExhaustedError, SessionBudget, resolve_session_budget
from app.models.schemas import KnowledgeGap
from app.prompts.reflector_v2 import (
    REFLECTOR_SYSTEM_PROMPT,
    ReflectorResult,
    build_reflector_prompt,
)
from app.services.llm_service import LLMService
from app.services.llm_service import llm_service as default_llm_service

logger = logging.getLogger(__name__)


async def reflector_node(
    state: DeepResearchState,
    config: RunnableConfig | None = None,
    *,
    llm: LLMService | None = None,
    budget: SessionBudget | None = None,
) -> dict[str, Any]:
    """
    Rigorously evaluate collected findings against approved sub-questions.
    Computes mathematical coverage score and extracts targeted knowledge gaps.
    """
    if state.get("status") in ("FAILED", "CANCELLED"):
        return {}

    logger.info("🪞 Reflector: Evaluating research coverage and gaps...")

    research_question = state.get("normalized_topic") or state.get("research_question", "")
    sub_questions = state.get("research_plan", [])
    findings = list(state.get("findings") or state.get("extracted_findings") or [])
    loop_count = state.get("loop_count", 0)
    max_loops = state.get("max_loops", 3)
    is_targeted = bool(state.get("targeted_re_search_active", False))

    active_budget = resolve_session_budget(state, config, budget)
    service = llm or default_llm_service

    # Build concise findings summary
    findings_lines = [
        f"- [Confidence: {f.confidence_score:.2f}] (Sources: {', '.join(f.source_ids)}): {f.claim}"
        for f in findings
    ]
    findings_summary = "\n".join(findings_lines)

    sq_data = [
        {"id": sq.id, "question": sq.question, "target_source": sq.target_source}
        for sq in sub_questions
    ]

    user_prompt = build_reflector_prompt(
        research_question=research_question,
        sub_questions=sq_data,
        findings_summary=findings_summary,
        loop_count=loop_count,
        max_loops=max_loops,
    )

    try:
        active_budget.check_hard_limits()
        llm_res = await service.generate_structured(
            prompt=user_prompt,
            response_schema=ReflectorResult,
            system_instruction=REFLECTOR_SYSTEM_PROMPT,
            temperature=0.1,
            budget=active_budget,
        )
        result: ReflectorResult = llm_res.data

        # Mathematical coverage aggregation per W4-4
        evals = result.sub_question_evaluations
        if evals:
            coverage_score = sum(e.coverage_score for e in evals) / len(evals)
            sub_scores = {e.sub_question_id: e.coverage_score for e in evals}
        else:
            coverage_score = 0.0
            sub_scores = {}

        # Round to 2 decimal places
        coverage_score = round(coverage_score, 2)

        # Bounded targeted re-search (v1.1 P4): re-score only — do NOT increment loop_count or emit new gaps.
        next_loop_count = loop_count if is_targeted else loop_count + 1
        gaps: list[KnowledgeGap] = []
        if not is_targeted and coverage_score < 0.75 and next_loop_count < max_loops:
            gaps = result.recommended_gaps[:2]  # Cap at 2 per W4-4

        logger.info(
            f"🪞 Reflector: {'Targeted re-score' if is_targeted else f'Loop {next_loop_count}/{max_loops}'} -> "
            f"Coverage Score = {coverage_score:.2f} (Threshold 0.75), "
            f"{len(gaps)} gaps identified, {len(result.contradictions)} contradictions"
        )

        return {
            "coverage_score": coverage_score,
            "sub_question_scores": sub_scores,
            "knowledge_gaps": gaps,
            "reflection_summary": result.overall_assessment,
            "loop_count": next_loop_count,
            "tokens_used": state.get("tokens_used", 0) + llm_res.total_tokens,
            "input_tokens": state.get("input_tokens", 0) + llm_res.input_tokens,
            "output_tokens": state.get("output_tokens", 0) + llm_res.output_tokens,
            "status": "REFLECTING",
        }

    except BudgetExhaustedError as exc:
        err_msg = f"Reflector stopped by SessionBudget: {str(exc)}"
        logger.error(f"❌ {err_msg}")
        return {
            "status": "FAILED",
            "errors": [err_msg],
        }
    except Exception as exc:
        err_msg = f"Reflector failed: {str(exc)}"
        logger.error(f"❌ {err_msg}")
        return {
            "coverage_score": 0.0,
            "knowledge_gaps": [],
            "loop_count": loop_count if is_targeted else loop_count + 1,
            "errors": [err_msg],
        }
