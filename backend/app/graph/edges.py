"""
Conditional edge functions for LangGraph routing.
Controls loop convergence, circuit breaker, and HITL branching.

Spec compliance:
- docs/spec/00_overview.md (Đồ thị LangGraph: 7 node xử lý + 3 node HITL)
- docs/plan.md (W4-3, W4-8)
"""

from __future__ import annotations

import logging

from langgraph.graph import END

from app.graph.state import DeepResearchState

logger = logging.getLogger(__name__)


def route_after_plan_approval(state: DeepResearchState) -> str:
    """
    Route execution after HITL 1 (Plan Approval).
    - If user cancelled or planning failed -> END
    - If user requested replan (status == "PLANNING") -> planner
    - Otherwise -> searcher
    """
    status = state.get("status")
    if status in ("CANCELLED", "FAILED"):
        return END
    if status == "PLANNING":
        return "planner"
    return "searcher"


def route_after_source_curation(state: DeepResearchState) -> str:
    """
    Route execution after HITL 2 (Source Curation).
    - If user cancelled -> END
    - Otherwise -> reader
    """
    status = state.get("status")
    if status in ("CANCELLED", "FAILED"):
        return END
    return "reader"


def should_continue(state: DeepResearchState) -> str:
    """
    Conditional edge after the Reflector node.
    Decides whether to loop back to Searcher or proceed to Synthesizer.

    Conditions to loop back to 'searcher':
    - status is not FAILED/CANCELLED
    - coverage_score < 0.75
    - loop_count < max_loops

    Conditions to proceed to 'synthesizer':
    - coverage_score >= 0.75 OR loop_count >= max_loops
    """
    status = state.get("status")
    if status in ("CANCELLED", "FAILED"):
        return END

    # Bounded Targeted Re-Search safeguard (v1.1 P4 — Mục 7):
    # ALWAYS return to synthesizer after 1 mini-loop — never allow a 2nd search loop.
    if state.get("targeted_re_search_active", False):
        logger.info("🔁 Edge: Bounded targeted re-search finished 1 mini-loop -> proceeding to synthesizer")
        return "synthesizer"

    coverage = state.get("coverage_score", 0.0)
    loop_count = state.get("loop_count", 0)
    max_loops = state.get("max_loops", 3)

    # Circuit Breaker: proceed to synthesis if loop limit reached
    if loop_count >= max_loops:
        logger.info(f"🔁 Edge: Loop limit reached ({loop_count}/{max_loops}) -> proceeding to synthesizer")
        return "synthesizer"

    # Coverage criteria: proceed if satisfied
    if coverage >= 0.75:
        logger.info(f"🔁 Edge: Coverage threshold met ({coverage:.2f} >= 0.75) -> proceeding to synthesizer")
        return "synthesizer"

    # Otherwise, loop back to Searcher with newly generated knowledge gaps
    logger.info(
        f"🔁 Edge: Coverage insufficient ({coverage:.2f} < 0.75, loop {loop_count}/{max_loops}) -> looping to searcher"
    )
    return "searcher"


def route_after_report_review(state: DeepResearchState) -> str:
    """
    Conditional edge after HITL 3 (Report Review).
    - If approved -> END (status COMPLETED)
    - If rewrite requested and rewrite_count <= max_rewrites -> synthesizer
    - If cancelled or failed -> END
    """
    status = state.get("status")
    if status in ("CANCELLED", "FAILED"):
        return END

    if state.get("report_approved", False):
        return END

    if status == "SEARCHING" and state.get("targeted_re_search_active", False):
        logger.info(
            "🔎 Edge: Routing from HITL 3 to searcher for bounded targeted re-search (rewrite #%s)",
            state.get("rewrite_count", 1),
        )
        return "searcher"

    if status == "SYNTHESIZING":
        logger.info(f"✍️ Edge: Routing back to synthesizer for rewrite #{state.get('rewrite_count', 1)}")
        return "synthesizer"

    return END
