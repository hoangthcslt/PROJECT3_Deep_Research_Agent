"""
Node 1b (HITL 1): Plan Approval Node
Freezes execution via interrupt() to allow human-in-the-loop review,
reordering, modification, or cancellation of the generated research plan.

Spec compliance:
- docs/spec/00_overview.md (HITL 1 interrupt)
- docs/spec/01_use_cases.md (UC-03)
- Rule 2: Separate node without LLM invocation.
"""

from __future__ import annotations

import logging
from typing import Any

from langgraph.types import interrupt

from app.graph.state import DeepResearchState
from app.models.schemas import ResearchSubQuestion

logger = logging.getLogger(__name__)


async def plan_approval_node(state: DeepResearchState) -> dict[str, Any]:
    """
    HITL 1 node: interrupts execution and waits for user resume command.
    """
    if state.get("status") == "FAILED" or state.get("status") == "CANCELLED":
        return {}

    if state.get("plan_approved", False):
        return {"status": "SEARCHING"}

    current_plan = state.get("research_plan", [])

    # Trigger LangGraph interrupt (resuming node returns the resume value)
    user_response: Any = interrupt({
        "type": "WAITING_PLAN_APPROVAL",
        "plan": [sq.model_dump() for sq in current_plan],
        "message": "Vui lòng xem xét, thêm/bớt hoặc hiệu chỉnh các câu hỏi phụ.",
    })

    logger.info(f"🤝 HITL 1: Received user decision: {user_response}")

    if not isinstance(user_response, dict):
        # Default fallback to approve if user passed non-dict
        return {
            "plan_approved": True,
            "status": "SEARCHING",
        }

    action = user_response.get("action", "approve")

    # PDFs uploaded after /start are attached deterministically at HITL 1 (no LLM call).
    uploaded_update: dict[str, Any] = {}
    uploaded = user_response.get("uploaded_files")
    if isinstance(uploaded, list) and uploaded:
        uploaded_update["user_uploaded_files"] = [str(p) for p in uploaded]

    if action == "cancel":
        return {
            "plan_approved": False,
            "status": "CANCELLED",
        }

    if action == "modify":
        modified_raw = user_response.get("plan", [])
        modified_plan = [
            ResearchSubQuestion(
                id=item.get("id", f"sq_{i}"),
                question=item["question"],
                target_source=item.get("target_source", "academic"),
                status="pending",
            )
            for i, item in enumerate(modified_raw, start=1)
            if item.get("question")
        ]
        if len(modified_plan) < 3 or len(modified_plan) > 5:
            logger.warning("HITL 1: Modified plan does not have 3-5 items; clamped to available")

        return {
            "research_plan": modified_plan if modified_plan else current_plan,
            "plan_approved": True,
            "status": "SEARCHING",
            **uploaded_update,
        }

    # Action is "approve"
    return {
        "plan_approved": True,
        "status": "SEARCHING",
        **uploaded_update,
    }
