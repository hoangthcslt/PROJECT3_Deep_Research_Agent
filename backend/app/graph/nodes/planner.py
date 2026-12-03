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
from typing import Any

from langchain_core.runnables import RunnableConfig

from app.graph.state import DeepResearchState
from app.guardrails.content_safety import check_content_safety
from app.models.budget import SessionBudget, resolve_session_budget
from app.models.schemas import ResearchSubQuestion
from app.prompts.planner_v1 import (
    PLANNER_SYSTEM_PROMPT,
    PlannerResult,
    build_planner_prompt,
)
from app.services.llm_service import LLMService
from app.services.llm_service import llm_service as default_llm_service

logger = logging.getLogger(__name__)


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

    # Content safety check
    safety_violation = check_content_safety(question)
    if safety_violation:
        logger.warning(f"🚫 Planner: Unsafe topic rejected: {safety_violation}")
        return {
            "status": "FAILED",
            "errors": [safety_violation],
        }

    active_budget = resolve_session_budget(state, config, budget)
    service = llm or default_llm_service
    user_prompt = build_planner_prompt(research_question=question, year_range=year_range)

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

        sub_questions: list[ResearchSubQuestion] = [
            ResearchSubQuestion(
                id=sq.id,
                question=sq.question,
                target_source=sq.target_source,
                status="pending",
            )
            for sq in result.sub_questions
        ]

        logger.info(
            f"📋 Planner: Generated {len(sub_questions)} sub-questions for domain '{result.domain}'"
        )

        return {
            "research_plan": sub_questions,
            "status": "WAITING_PLAN_APPROVAL",
            "plan_approved": False,
            "loop_count": 0,
            "max_loops": state.get("max_loops", 3),
            "tokens_used": state.get("tokens_used", 0) + llm_res.total_tokens,
            "input_tokens": state.get("input_tokens", 0) + llm_res.input_tokens,
            "output_tokens": state.get("output_tokens", 0) + llm_res.output_tokens,
        }

    except Exception as exc:
        err_msg = f"Planner failed: {str(exc)}"
        logger.error(f"❌ {err_msg}")
        return {
            "status": "FAILED",
            "errors": [err_msg],
        }
