"""
LangGraph State Schema — the central data structure flowing through
the 7 processing nodes and 3 HITL interrupt nodes of Mowsis Deep Research Agent.

Spec compliance:
- docs/spec/00_overview.md (Đồ thị LangGraph, Ngân sách)
- docs/spec/02_data_and_api.md (Trạng thái chia sẻ DeepResearchState)
"""

from __future__ import annotations

import operator
import re
from typing import Annotated, Any

from typing_extensions import TypedDict

from app.models.schemas import (
    Entity,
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


def _merge_unique_findings(
    existing: list[ExtractedFinding],
    incoming: list[ExtractedFinding],
) -> list[ExtractedFinding]:
    """Deduplicate findings across reflection loops by normalized (claim, evidence)."""
    result = list(existing)

    def _key(f: ExtractedFinding) -> tuple[str, str]:
        claim_k = re.sub(r"\s+", " ", f.claim.strip().lower())
        ev_k = re.sub(r"\s+", " ", f.evidence.strip().lower())
        return (claim_k, ev_k)

    seen = {_key(f) for f in existing}
    for item in incoming:
        k = _key(item)
        if k in seen:
            continue
        result.append(item)
        seen.add(k)
    return result


def _merge_unique_entities(
    existing: list[Entity],
    incoming: list[Entity],
) -> list[Entity]:
    """Deduplicate extracted Knowledge Graph entities by case-insensitive name."""
    result = list(existing)
    seen = {e.name.strip().lower() for e in existing if e.name.strip()}
    for ent in incoming:
        key = ent.name.strip().lower()
        if not key or key in seen:
            continue
        result.append(ent)
        seen.add(key)
    return result


def _merge_unique_documents(
    existing: list[dict[str, Any]],
    incoming: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Deduplicate read documents across reflection loops by source_id."""
    result = list(existing)
    seen_ids = {d.get("source_id") for d in existing if d.get("source_id")}
    for doc in incoming:
        sid = doc.get("source_id")
        if sid and sid in seen_ids:
            continue
        result.append(doc)
        if sid:
            seen_ids.add(sid)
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
    priority_urls: list[str]                               # Optional user-supplied priority URLs
    output_language: str                                   # "auto" | "vi" | "en"

    # ═══ Planning & HITL 1 ═══
    research_plan: list[ResearchSubQuestion]               # 3-5 sub-questions
    plan_approved: bool
    normalized_topic: str                                  # Distilled <= 200 char title for downstream nodes
    scope_status: str                                      # "in_scope" | "interdisciplinary_it" | "out_of_domain" | "non_research"
    scope_warning: str | None                              # Soft warning when out_of_domain & STRICT_IT_DOMAIN=False
    research_goal: str                                     # "overview" | "technical" | "critical"
    research_domain: str                                   # Classified domain from PlannerResult
    auto_approve_plan: bool                                # Skip HITL 1 interrupt when True (unless scope_warning)
    plan_feedback: str | None                              # Natural-language guidance for 1-shot replan
    replan_count: int                                      # Current replan count (0..1)

    # ═══ Sourcing & HITL 2 ═══
    # Primary field per Spec 02: `sources`
    sources: Annotated[list[SourceMetadata], _merge_unique_sources]
    # Backward compatibility alias for scaffold
    sources_found: Annotated[list[SourceMetadata], _merge_unique_sources]
    approved_source_ids: list[str]                         # REF_X IDs selected in HITL 2
    latest_new_source_ids: list[str]                       # Only source_ids discovered in the latest search loop

    # ═══ Reading & Ingestion ═══
    # Primary field per Spec 02: `documents`
    documents: Annotated[list[dict[str, Any]], _merge_unique_documents]
    # Backward compatibility alias
    documents_read: Annotated[list[dict[str, Any]], _merge_unique_documents]

    # ═══ Knowledge Extraction ═══
    # Primary field per Spec 02: `findings`
    findings: Annotated[list[ExtractedFinding], _merge_unique_findings]
    # Backward compatibility alias
    extracted_findings: Annotated[list[ExtractedFinding], _merge_unique_findings]
    entities: Annotated[list[Entity], _merge_unique_entities]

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
    citation_audit: dict[str, Any]                         # Citation Guard audit summary
    draft_history: list[dict[str, Any]]                    # Versioned HITL 3 draft snapshots (v0, v1, v2)
    rewrite_warning: str | None                            # Non-fatal warning when rewrite hits budget/LLM fallback
    targeted_re_search_active: bool                        # True during 1-shot bounded HITL 3 re-search mini-loop
    targeted_re_search_queries: list[str]                  # <= 2 targeted queries generated from HITL 3 feedback
    targeted_new_source_ids: list[str]                     # Only newly discovered source_ids from targeted re-search
    report_language: str                                   # Effective report language ("vi" | "en")

    # ═══ Resource & Safety Tracking (Spec 00 / W3-6) ═══
    tokens_used: int                                       # Cumulative total token consumption
    input_tokens: int                                      # Cumulative prompt/input tokens
    output_tokens: int                                     # Cumulative completion/output tokens
    status: str                                            # Current SessionStatus
    errors: Annotated[list[str], operator.add]             # Non-fatal warnings and audit logs
