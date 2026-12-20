"""
LangGraph Workflow Builder — Mowsis Deep Research Agent.
Assembles the complete 10-node pipeline (7 processing nodes + 3 HITL interrupt nodes)
with conditional edges, loop circuit breakers, and checkpointing.

Spec compliance:
- docs/spec/00_overview.md (Đồ thị LangGraph)
- docs/spec/02_data_and_api.md (Checkpointer)
- docs/plan.md (W4-1, W4-2, W4-3)
"""

from __future__ import annotations

import logging
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.graph.edges import (
    route_after_plan_approval,
    route_after_report_review,
    route_after_source_curation,
    should_continue,
)
from app.graph.nodes import (
    extractor_node,
    kg_builder_node,
    plan_approval_node,
    planner_node,
    reader_node,
    reflector_node,
    report_review_node,
    searcher_node,
    source_curation_node,
    synthesizer_node,
)
from app.graph.state import DeepResearchState

logger = logging.getLogger(__name__)


def build_research_graph(checkpointer: BaseCheckpointSaver | None = None) -> Any:
    """
    Build and compile the Deep Research Agent LangGraph workflow.

    Pipeline topology:
        START -> planner -> plan_approval (HITL 1)
              -> searcher -> source_curation (HITL 2)
              -> reader -> extractor -> kg_builder (pluggable)
              -> reflector --[coverage < 0.75 & loop < 3]--> searcher
                           --[coverage >= 0.75 | loop >= 3]--> synthesizer
              -> report_review (HITL 3)
                   --[rewrite & count < 2]--> synthesizer
                   --[approved / cancelled]--> END

    Args:
        checkpointer: Checkpoint persistence mechanism (MemorySaver or PostgresSaver).
                     Defaults to MemorySaver for in-memory execution and testing.

    Returns:
        Compiled LangGraph instance.
    """
    workflow = StateGraph(DeepResearchState)

    # ── 1. Register Processing & HITL Nodes ──
    workflow.add_node("planner", planner_node)
    workflow.add_node("plan_approval", plan_approval_node)
    workflow.add_node("searcher", searcher_node)
    workflow.add_node("source_curation", source_curation_node)
    workflow.add_node("reader", reader_node)
    workflow.add_node("extractor", extractor_node)
    workflow.add_node("kg_builder", kg_builder_node)
    workflow.add_node("reflector", reflector_node)
    workflow.add_node("synthesizer", synthesizer_node)
    workflow.add_node("report_review", report_review_node)

    # ── 2. Define Execution Graph Edges ──
    workflow.add_edge(START, "planner")
    workflow.add_edge("planner", "plan_approval")

    # HITL 1 branching: proceed to searcher, replan once via planner, or exit if cancelled/failed
    workflow.add_conditional_edges(
        "plan_approval",
        route_after_plan_approval,
        {
            "planner": "planner",
            "searcher": "searcher",
            END: END,
        },
    )

    workflow.add_edge("searcher", "source_curation")

    # HITL 2 branching: proceed to reader or exit if cancelled
    workflow.add_conditional_edges(
        "source_curation",
        route_after_source_curation,
        {
            "reader": "reader",
            END: END,
        },
    )

    # Sequential reading, extraction, graph building, and reflection
    workflow.add_edge("reader", "extractor")
    workflow.add_edge("extractor", "kg_builder")
    workflow.add_edge("kg_builder", "reflector")

    # Reflection loop: continue searching or proceed to report synthesis
    workflow.add_conditional_edges(
        "reflector",
        should_continue,
        {
            "searcher": "searcher",
            "synthesizer": "synthesizer",
            END: END,
        },
    )

    workflow.add_edge("synthesizer", "report_review")

    # HITL 3 branching: loop back to rewrite, bounded 1-loop re-search, or finalize
    workflow.add_conditional_edges(
        "report_review",
        route_after_report_review,
        {
            "synthesizer": "synthesizer",
            "searcher": "searcher",
            END: END,
        },
    )

    # ── 3. Compile with Checkpointer ──
    active_checkpointer = checkpointer if checkpointer is not None else MemorySaver()

    compiled_graph = workflow.compile(
        checkpointer=active_checkpointer,
    )

    logger.info("LangGraph research workflow compiled successfully with 10 nodes")
    return compiled_graph


# Singleton instance for general application use
research_graph = build_research_graph()
