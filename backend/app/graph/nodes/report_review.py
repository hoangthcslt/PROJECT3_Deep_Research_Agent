"""
Node 7b (HITL 3): Report Review Node
Freezes execution via interrupt() to allow the user to review the drafted survey,
approve final publication, or request targeted section rewrites (max 2 rewrites).

Spec compliance:
- docs/spec/00_overview.md (HITL 3 interrupt; max 2 rewrites)
- docs/spec/01_use_cases.md (UC-14)
- docs/plan.md (W4-2, W4-8)
- Rule 2: Separate node without LLM invocation.
"""

from __future__ import annotations

import logging
from typing import Any

from langgraph.types import interrupt

from app.config import settings
from app.graph.state import DeepResearchState

logger = logging.getLogger(__name__)


async def report_review_node(state: DeepResearchState) -> dict[str, Any]:
    """
    HITL 3 node: interrupts execution and waits for user report approval or rewrite request.
    """
    if state.get("status") in ("FAILED", "CANCELLED"):
        return {}

    draft = state.get("report_draft") or state.get("report") or ""
    rewrite_count = state.get("rewrite_count", 0)
    max_rewrites = state.get("max_rewrites", settings.max_rewrites)
    sources = list(state.get("sources") or state.get("sources_found") or [])

    # If HITL 3 is disabled in settings, auto-approve
    if not settings.enable_hitl_report_review:
        logger.info("⚡ HITL 3 is disabled; auto-approving report")
        return {
            "report_approved": True,
            "final_report": draft,
            "status": "COMPLETED",
        }

    # Trigger LangGraph interrupt
    user_response: Any = interrupt({
        "type": "WAITING_REPORT_APPROVAL",
        "report_draft": draft,
        "sources_count": len(sources),
        "rewrite_count": rewrite_count,
        "max_rewrites": max_rewrites,
        "message": "Báo cáo nghiên cứu đã sẵn sàng. Vui lòng phê duyệt hoặc gửi phản hồi viết lại.",
    })

    logger.info(f"🤝 HITL 3: Received user review decision: {user_response}")

    if not isinstance(user_response, dict):
        return {
            "report_approved": True,
            "final_report": draft,
            "status": "COMPLETED",
        }

    action = user_response.get("action", "approve")

    if action == "cancel":
        return {
            "report_approved": False,
            "status": "CANCELLED",
        }

    if action == "rewrite":
        feedback = user_response.get("feedback", "").strip()
        sections = user_response.get("sections", [])

        if rewrite_count >= max_rewrites:
            logger.warning(
                f"HITL 3: Rewrite requested ({rewrite_count}) reached maximum allowed ({max_rewrites}). Auto-finalizing."
            )
            return {
                "report_approved": True,
                "final_report": draft,
                "status": "COMPLETED",
                "errors": [f"Maximum rewrite limit ({max_rewrites}) reached; changes could not be applied."],
            }

        return {
            "report_approved": False,
            "review_feedback": feedback,
            "rewrite_sections": sections,
            "rewrite_count": rewrite_count + 1,
            "status": "SYNTHESIZING",
        }

    # Action is "approve"
    return {
        "report_approved": True,
        "final_report": draft,
        "status": "COMPLETED",
    }
