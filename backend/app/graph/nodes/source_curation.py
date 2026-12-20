"""
Node 2b (HITL 2): Source Curation Node
Freezes execution via interrupt() to allow the user to inspect, filter,
and approve candidate sources before deep reading.

Spec compliance:
- docs/spec/00_overview.md (HITL 2 interrupt; can be disabled by config)
- docs/spec/01_use_cases.md (UC-12)
- Rule 2: Separate node without LLM invocation.
"""

from __future__ import annotations

import logging
from typing import Any

from langgraph.types import interrupt

from app.config import settings
from app.graph.state import DeepResearchState

logger = logging.getLogger(__name__)


async def source_curation_node(state: DeepResearchState) -> dict[str, Any]:
    """
    HITL 2 node: interrupts execution and waits for user source selection.
    """
    if state.get("status") in ("FAILED", "CANCELLED"):
        return {}

    all_sources = list(state.get("sources") or state.get("sources_found") or [])
    all_source_ids = [s.source_id for s in all_sources]

    # Bounded Targeted Re-Search auto-passes HITL 2 without re-approving sources rejected in HITL 2
    if state.get("targeted_re_search_active", False):
        existing_approved = list(state.get("approved_source_ids") or [])
        targeted_new_ids = list(state.get("targeted_new_source_ids") or [])
        merged_approved = list(dict.fromkeys([*existing_approved, *targeted_new_ids]))
        logger.info(
            "⚡ HITL 2: Auto-passing during bounded targeted re-search (+%d new, %d total approved)",
            len(targeted_new_ids),
            len(merged_approved),
        )
        return {
            "approved_source_ids": merged_approved,
            "status": "READING",
        }

    # If HITL 2 is disabled via configuration, auto-approve all sources
    if not settings.enable_hitl_source_curation:
        logger.info("⚡ HITL 2 is disabled; auto-approving all discovered sources")
        return {
            "approved_source_ids": all_source_ids,
            "status": "READING",
        }

    # Trigger LangGraph interrupt
    user_response: Any = interrupt({
        "type": "WAITING_SOURCE_CURATION",
        "sources": [s.model_dump() for s in all_sources],
        "message": "Vui lòng chọn các nguồn tài liệu đáng tin cậy để đọc sâu.",
    })

    logger.info(f"🤝 HITL 2: Received user source selection: {user_response}")

    if not isinstance(user_response, dict):
        return {
            "approved_source_ids": all_source_ids,
            "status": "READING",
        }

    action = user_response.get("action", "approve")

    if action == "cancel":
        return {
            "status": "CANCELLED",
        }

    approved_ids: list[str] = user_response.get("approved_ids", [])
    if not approved_ids:
        # Fallback to all sources if empty list passed
        approved_ids = all_source_ids

    # Filter to only valid IDs
    approved_set = set(approved_ids)
    valid_approved_ids = [sid for sid in all_source_ids if sid in approved_set]

    return {
        "approved_source_ids": valid_approved_ids if valid_approved_ids else all_source_ids,
        "status": "READING",
    }
