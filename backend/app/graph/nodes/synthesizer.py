"""
Node 7: Report Synthesizer
Synthesizes a 5-section Markdown research survey strictly grounded in retrieved findings,
using inline citations [^REF_X]. Passes draft through Citation Guardrail to prune hallucinated citations.
Supports rewrite iterations based on HITL 3 feedback.

Spec compliance:
- docs/spec/00_overview.md (No Citation, No Claim; 5 sections)
- docs/spec/01_use_cases.md (UC-07, UC-14)
- docs/plan.md (W4-2, W4-5, W4-8)
- Rule 2: LLM synthesis only; interrupt() is in report_review node.
"""

from __future__ import annotations

import logging
from typing import Any

from app.graph.state import DeepResearchState
from app.guardrails.citation_guard import audit_report_citations
from app.models.budget import SessionBudget
from app.prompts.synthesizer_v1 import (
    SYNTHESIZER_SYSTEM_PROMPT,
    build_synthesizer_prompt,
)
from app.services.llm_service import LLMService
from app.services.llm_service import llm_service as default_llm_service

logger = logging.getLogger(__name__)


async def synthesizer_node(
    state: DeepResearchState,
    *,
    llm: LLMService | None = None,
    budget: SessionBudget | None = None,
) -> dict[str, Any]:
    """
    Synthesize complete research report and sanitize citations.
    """
    if state.get("status") in ("FAILED", "CANCELLED"):
        return {}

    logger.info("📝 Synthesizer: Generating structured research survey...")

    research_question = state.get("research_question", "")
    findings = list(state.get("findings") or state.get("extracted_findings") or [])
    sources = list(state.get("sources") or state.get("sources_found") or [])
    user_feedback = state.get("review_feedback") or state.get("user_feedback")
    rewrite_sections = state.get("rewrite_sections")
    previous_draft = state.get("report_draft") or state.get("report")

    service = llm or default_llm_service

    # Build sources catalog
    sources_catalog_lines = [
        f"- [^{s.source_id}]: {', '.join(s.authors) if s.authors else 'Unknown'}, \"{s.title}\" "
        f"({s.year or 'n.d.'}), {s.doi or s.url or 'Uploaded PDF'}"
        for s in sources
    ]
    sources_catalog = "\n".join(sources_catalog_lines)

    # Build findings context
    findings_blocks = []
    for idx, f in enumerate(findings, start=1):
        sources_str = ", ".join([f"[^{sid}]" for sid in f.source_ids])
        findings_blocks.append(
            f"Finding {idx} ({sources_str}):\n"
            f"  Claim: {f.claim}\n"
            f"  Evidence: {f.evidence}\n"
        )
    findings_context = "\n".join(findings_blocks)

    user_prompt = build_synthesizer_prompt(
        research_question=research_question,
        findings_context=findings_context,
        sources_catalog=sources_catalog,
        user_feedback=user_feedback,
        rewrite_sections=rewrite_sections,
        previous_draft=previous_draft,
    )

    try:
        llm_res = await service.generate_text(
            prompt=user_prompt,
            system_instruction=SYNTHESIZER_SYSTEM_PROMPT,
            temperature=0.2,
            budget=budget,
        )
        raw_report = llm_res.data

        # Audit and sanitize report citations (removes hallucinated tags)
        audit_result = audit_report_citations(
            report_markdown=raw_report,
            sources=sources,
            check_uncited=True,
        )

        sanitized_report = audit_result.sanitized_report

        logger.info(
            f"📝 Synthesizer: Generated report ({len(sanitized_report)} chars, "
            f"{audit_result.valid_citations_count} valid citations, "
            f"{len(audit_result.hallucinated_source_ids)} hallucinated citations pruned)"
        )

        return {
            "report": sanitized_report,
            "report_draft": sanitized_report,
            "status": "WAITING_REPORT_APPROVAL",
            "tokens_used": state.get("tokens_used", 0) + llm_res.total_tokens,
        }

    except Exception as exc:
        err_msg = f"Synthesizer failed: {str(exc)}"
        logger.error(f"❌ {err_msg}")
        return {
            "status": "FAILED",
            "errors": [err_msg],
        }
