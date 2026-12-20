"""
Node 1: Research Planner
Decomposes the research question into 3-5 sub-questions with search strategy.
Uses LLMService with SessionBudget tracking.

Spec compliance:
- docs/spec/00_overview.md
- docs/spec/01_use_cases.md (UC-02)
- docs/plan.md (W4-1, W4-2)
- Rule 2: LLM call only; interrupt() is in a separate node (plan_approval).
"""

import logging
from pathlib import Path
from typing import Any

from langchain_core.runnables import RunnableConfig

from app.config import settings
from app.graph.state import DeepResearchState
from app.guardrails.content_safety import sanitize_external_data, validate_research_query
from app.models.budget import SessionBudget, resolve_session_budget
from app.models.schemas import ResearchSubQuestion
from app.prompts.planner_v2 import (
    PLANNER_SYSTEM_PROMPT,
    PlannerResult,
    build_planner_prompt,
)
from app.services.chunking import extract_structural_preview
from app.services.llm_service import LLMService
from app.services.llm_service import llm_service as default_llm_service
from app.tools.parse_pdf import parse_pdf

logger = logging.getLogger(__name__)


def _extract_uploaded_pdf_preview(file_paths: list[str], max_chars_per_pdf: int = 3000) -> str | None:
    """Build a sanitized structural preview (title/abstract/outline/conclusion) of attached PDFs for Planner."""
    if not file_paths:
        return None
    snippets: list[str] = []
    for raw_path in file_paths[:2]:
        path = Path(raw_path)
        if not path.is_file():
            continue
        try:
            parsed = parse_pdf(str(path))
            if parsed.full_text:
                preview = extract_structural_preview(parsed.full_text, max_chars=max_chars_per_pdf)
                cleaned = sanitize_external_data(preview)
                snippets.append(f"[Attached PDF: {path.name}]\n{cleaned}")
        except Exception as exc:
            logger.warning("⚠️ Planner: Could not preview attached PDF %s: %s", raw_path, exc)
    return "\n\n".join(snippets) if snippets else None


async def planner_node(
    state: DeepResearchState,
    config: RunnableConfig | None = None,
    *,
    llm: LLMService | None = None,
    budget: SessionBudget | None = None,
) -> dict[str, Any]:
    """
    Decompose the research question into 3-5 sub-questions using LLMService.
    Does NOT call interrupt(); plan approval is handled by `plan_approval_node`.
    """
    logger.info("📋 Planner: Decomposing research question...")

    question = state.get("research_question", "").strip()
    year_range = state.get("year_range")
    research_goal = str(state.get("research_goal") or "technical")
    raw_plan_feedback = state.get("plan_feedback")

    # Tier 1 deterministic input & safety guardrail
    validation_error = validate_research_query(question)
    if validation_error:
        logger.warning("🚫 Planner: Topic rejected by Tier 1 guardrail: %s", validation_error)
        return {
            "status": "FAILED",
            "errors": [validation_error],
        }

    sanitized_question = sanitize_external_data(question)
    sanitized_feedback = (
        sanitize_external_data(str(raw_plan_feedback))
        if raw_plan_feedback and str(raw_plan_feedback).strip()
        else None
    )

    active_budget = resolve_session_budget(state, config, budget)
    service = llm or default_llm_service
    uploaded_files = list(state.get("user_uploaded_files") or [])
    pdf_context = _extract_uploaded_pdf_preview(uploaded_files)
    user_prompt = build_planner_prompt(
        research_question=sanitized_question,
        year_range=year_range,
        context_notes=pdf_context,
        research_goal=research_goal,
        plan_feedback=sanitized_feedback,
    )

    try:
        active_budget.check_hard_limits()
        llm_res = await service.generate_structured(
            prompt=user_prompt,
            response_schema=PlannerResult,
            system_instruction=PLANNER_SYSTEM_PROMPT,
            temperature=0.2,
            budget=active_budget,
        )
        result: PlannerResult = llm_res.data

        scope_status = result.scope_status or "in_scope"
        scope_reason = (result.scope_reason or "").strip()
        normalized_topic = (result.normalized_topic or "").strip()[:200] or sanitized_question[:200]

        token_update: dict[str, Any] = {
            "tokens_used": state.get("tokens_used", 0) + llm_res.total_tokens,
            "input_tokens": state.get("input_tokens", 0) + llm_res.input_tokens,
            "output_tokens": state.get("output_tokens", 0) + llm_res.output_tokens,
        }

        # Tier 2 scope & domain guardrail (0 extra LLM calls; runs before Searcher/Qdrant)
        if scope_status == "non_research":
            reason = scope_reason or "Yêu cầu không phải đề tài nghiên cứu học thuật hoặc kỹ thuật."
            logger.warning("🚫 Planner: Rejected non-research query (%s)", reason)
            return {
                **token_update,
                "scope_status": scope_status,
                "research_domain": result.domain,
                "normalized_topic": normalized_topic,
                "plan_feedback": None,
                "status": "FAILED",
                "errors": [f"REJECTED_NON_RESEARCH: {reason}"],
            }

        scope_warning: str | None = None
        if scope_status == "out_of_domain":
            reason = scope_reason or "Đề tài nằm ngoài phạm vi Khoa học Máy tính / CNTT."
            if settings.strict_it_domain:
                logger.warning("🚫 Planner: Rejected out-of-domain query (%s)", reason)
                return {
                    **token_update,
                    "scope_status": scope_status,
                    "research_domain": result.domain,
                    "normalized_topic": normalized_topic,
                    "plan_feedback": None,
                    "status": "FAILED",
                    "errors": [f"REJECTED_OUT_OF_DOMAIN: {reason}"],
                }
            scope_warning = reason

        sub_questions: list[ResearchSubQuestion] = [
            ResearchSubQuestion(
                id=sq.id,
                question=sq.question,
                target_source=sq.target_source,
                status="pending",
                rationale=sq.rationale,
            )
            for sq in result.sub_questions
        ]

        logger.info(
            "📋 Planner: Generated %d sub-questions for domain '%s' (scope=%s, goal=%s)",
            len(sub_questions),
            result.domain,
            scope_status,
            research_goal,
        )

        return {
            "research_plan": sub_questions,
            "research_domain": result.domain,
            "normalized_topic": normalized_topic,
            "scope_status": scope_status,
            "scope_warning": scope_warning,
            "plan_feedback": None,
            "status": "WAITING_PLAN_APPROVAL",
            "plan_approved": False,
            "loop_count": 0,
            "max_loops": state.get("max_loops", 3),
            **token_update,
        }

    except Exception as exc:
        err_msg = f"Planner failed: {str(exc)}"
        logger.error(f"❌ {err_msg}")
        return {
            "status": "FAILED",
            "errors": [err_msg],
        }
