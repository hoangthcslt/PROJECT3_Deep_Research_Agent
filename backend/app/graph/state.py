"""
LangGraph State Schema — the central data structure flowing through
the 7 processing nodes and 3 HITL interrupt nodes of Mowsis Deep Research Agent.

Spec compliance:
- docs/spec/00_overview.md (Đồ thị LangGraph, Ngân sách)
- docs/spec/02_data_and_api.md (Trạng thái chia sẻ DeepResearchState)
"""

from __future__ import annotations

import operator
from typing import Annotated, Any

from typing_extensions import TypedDict

from app.models.schemas import (
    ExtractedFinding,
    KnowledgeGap,
    ResearchSubQuestion,
    SourceMetadata,
)


def _merge_unique_sources(
    existing: list[SourceMetadata],
    incoming: list[SourceMetadata],
) -> list[SourceMetadata]:
    """
    Reducer for sources: appends incoming sources, deduplicating by URL and DOI.
    Preserves order of discovery.
    """
    result = list(existing)
    seen_urls = {s.url for s in existing if s.url}
    seen_dois = {s.doi for s in existing if s.doi}
    seen_ids = {s.source_id for s in existing}

    for src in incoming:
        if src.source_id in seen_ids:
            continue
        if src.url and src.url in seen_urls:
            continue
        if src.doi and src.doi in seen_dois:
            continue

        result.append(src)
        seen_ids.add(src.source_id)
        if src.url:
            seen_urls.add(src.url)
        if src.doi:
            seen_dois.add(src.doi)

    return result


class DeepResearchState(TypedDict, total=False):
    """
    Central LangGraph state schema for Mowsis Deep Research pipeline.

    Reducers:
    - Annotated[..., operator.add] / custom reducer: appends across iterations.
    - Other fields: overwritten by the latest node returning them.
    """

    # ═══ Identity & Configuration (Spec 02) ═══
    session_id: str
    research_question: str
    depth: str                                              # "quick" | "standard" | "deep"
    year_range: tuple[int | None, int | None] | None       # (year_from, year_to)
    user_uploaded_files: list[str]                         # File paths to local PDFs

    # ═══ Planning & HITL 1 ═══
    research_plan: list[ResearchSubQuestion]               # 3-5 sub-questions
    plan_approved: bool

    # ═══ Sourcing & HITL 2 ═══
    # Primary field per Spec 02: `sources`
    sources: Annotated[list[SourceMetadata], _merge_unique_sources]
    # Backward compatibility alias for scaffold
    sources_found: Annotated[list[SourceMetadata], _merge_unique_sources]
    approved_source_ids: list[str]                         # REF_X IDs selected in HITL 2

    # ═══ Reading & Ingestion ═══
    # Primary field per Spec 02: `documents`
    documents: Annotated[list[dict[str, Any]], operator.add]
    # Backward compatibility alias
    documents_read: Annotated[list[dict[str, Any]], operator.add]

    # ═══ Knowledge Extraction ═══
    # Primary field per Spec 02: `findings`
    findings: Annotated[list[ExtractedFinding], operator.add]
    # Backward compatibility alias
    extracted_findings: Annotated[list[ExtractedFinding], operator.add]

    # ═══ Reflection & Convergence (Spec 00 / W4-4) ═══
    coverage_score: float                                  # Aggregate 0.0 - 1.0 (threshold 0.75)
    sub_question_scores: dict[str, float]                  # Coverage score per sub-question id
    knowledge_gaps: list[KnowledgeGap]
    reflection_summary: str
    loop_count: int                                        # Current reflection loop (0, 1, 2)
    max_loops: int                                         # Hard limit (default 3)

    # ═══ Synthesis & HITL 3 (Spec 00 / UC-14 / W4-8) ═══
    report: str | None                                     # Final synthesized Markdown report
    report_draft: str | None                               # Draft before HITL 3 approval
    final_report: str | None                               # Finalized report after approval
    report_approved: bool
    review_feedback: str | None                            # User feedback when requesting rewrite
    user_feedback: str | None                              # Alias for backward compatibility
    rewrite_count: int                                     # Current rewrite count (0, 1, 2)
    max_rewrites: int                                      # Hard limit (default 2)
    rewrite_sections: list[str]                            # Specific section titles to rewrite

    # ═══ Resource & Safety Tracking (Spec 00 / W3-6) ═══
    tokens_used: int                                       # Cumulative token consumption
    status: str                                            # Current SessionStatus
    errors: Annotated[list[str], operator.add]             # Non-fatal warnings and audit logs
