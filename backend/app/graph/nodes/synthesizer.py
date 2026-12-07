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

import logging
from collections.abc import Callable
from typing import Any

from langchain_core.runnables import RunnableConfig

from app.config import settings
from app.graph.state import DeepResearchState
from app.guardrails.citation_guard import (
    audit_report_citations,
    extract_inline_citations,
    prune_uncited_claim_sentences,
    strip_dead_link_citations,
    verify_all_source_links,
    verify_evidence_in_documents,
)
from app.models.budget import BudgetExhaustedError, SessionBudget, resolve_session_budget
from app.prompts.synthesizer_v2 import (
    SYNTHESIZER_SYSTEM_PROMPT,
    build_synthesizer_prompt,
)
from app.services.llm_service import LLMService
from app.services.llm_service import llm_service as default_llm_service

logger = logging.getLogger(__name__)


async def synthesizer_node(
    state: DeepResearchState,
    config: RunnableConfig | None = None,
    *,
    llm: LLMService | None = None,
    budget: SessionBudget | None = None,
    verify_links: bool | None = None,
    verify_links_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """
    Synthesize complete 5-section research report and enforce full Citation Guardrail:
    1. Verify finding evidence against ingested documents (when documents exist).
    2. Generate structured Markdown survey with inline [^REF_X] tags.
    3. Strip hallucinated [^REF_X] citations.
    4. Optionally verify live HTTP/DOI accessibility of cited sources and strip dead links.
    5. Repair (max 1 pass within budget) or deterministically prune uncited factual claims.
    """
    if state.get("status") in ("FAILED", "CANCELLED"):
        return {}

    logger.info("📝 Synthesizer: Generating structured research survey...")

    research_question = state.get("research_question", "")
    findings = list(state.get("findings") or state.get("extracted_findings") or [])
    sources = list(state.get("sources") or state.get("sources_found") or [])
    documents = list(state.get("documents") or state.get("documents_read") or [])
    user_feedback = state.get("review_feedback") or state.get("user_feedback")
    rewrite_sections = state.get("rewrite_sections")
    previous_draft = state.get("report_draft") or state.get("report")

    active_budget = resolve_session_budget(state, config, budget)
    service = llm or default_llm_service
    configurable = (config or {}).get("configurable") or {}
    disable_citation_guard = bool(configurable.get("disable_citation_guard", False))

    # Step 1: Verify finding evidence against read documents when documents are available
    unverified_evidence_claims: list[str] = []
    grounded_findings = findings
    if findings and documents and not disable_citation_guard:
        verified_map, unverified_evidence_claims = verify_evidence_in_documents(findings, documents)
        grounded_findings = [
            f for idx, f in enumerate(findings) if verified_map.get(f"finding_{idx}", False)
        ]
        if unverified_evidence_claims:
            logger.warning(
                "🛡️ CitationGuard: Filtered %d finding(s) whose evidence was not verified in documents",
                len(unverified_evidence_claims),
            )

    # Build sources catalog strictly scoped to sources backing grounded findings
    # (prevents LLM from misattributing claims to unread/unrelated candidate sources)
    grounded_source_ids = {sid for f in grounded_findings for sid in f.source_ids}
    catalog_sources = (
        [s for s in sources if s.source_id in grounded_source_ids]
        if grounded_source_ids
        else sources
    )
    sources_catalog_lines = [
        f"- [^{s.source_id}]: {', '.join(s.authors) if s.authors else 'Unknown'}, \"{s.title}\" "
        f"({s.year or 'n.d.'}), {s.doi or s.url or 'Uploaded PDF'}"
        for s in catalog_sources
    ]
    sources_catalog = "\n".join(sources_catalog_lines)

    # Build findings context with explicit verbatim citation tag instructions per finding
    findings_blocks = []
    for idx, f in enumerate(grounded_findings, start=1):
        sources_str = "".join([f"[^{sid}]" for sid in f.source_ids])
        findings_blocks.append(
            f"Finding {idx} [EXACT CITATION TAGS TO USE: {sources_str}]:\n"
            f"  Claim: {f.claim} {sources_str}\n"
            f"  Evidence: {f.evidence} {sources_str}\n"
        )
    findings_context = "\n".join(findings_blocks)

    user_prompt = build_synthesizer_prompt(
        research_question=research_question,
        findings_context=findings_context,
        sources_catalog=sources_catalog,
        user_feedback=user_feedback,
        rewrite_sections=rewrite_sections,
        previous_draft=previous_draft,
        coverage_score=state.get("coverage_score"),
        reflection_summary=state.get("reflection_summary"),
    )

    in_tokens_delta = 0
    out_tokens_delta = 0
    total_tokens_delta = 0

    try:
        active_budget.check_hard_limits()
        llm_res = await service.generate_text(
            prompt=user_prompt,
            system_instruction=SYNTHESIZER_SYSTEM_PROMPT,
            temperature=0.2,
            budget=active_budget,
        )
        in_tokens_delta += llm_res.input_tokens
        out_tokens_delta += llm_res.output_tokens
        total_tokens_delta += llm_res.total_tokens
        raw_report = llm_res.data

        # Step 2: Audit inline [^REF_X] citations & detect uncited factual claims
        audit_result = audit_report_citations(
            report_markdown=raw_report,
            sources=sources,
            check_uncited=True,
        )
        if disable_citation_guard:
            # Ablation mode (W6-4): keep raw report untouched while still recording audit metrics
            sanitized_report = raw_report
        else:
            sanitized_report = audit_result.sanitized_report

        # Step 3: Repair (1 pass) or prune uncited factual sentences per Rule 1
        if not disable_citation_guard and audit_result.uncited_claim_sentences and sources:
            try:
                active_budget.check_hard_limits()
                uncited_list = "\n".join(f"- {s}" for s in audit_result.uncited_claim_sentences[:8])
                repair_prompt = (
                    f"{user_prompt}\n\n"
                    "[CITATION GUARDRAIL REPAIR]\n"
                    "The following factual sentences lacked inline [^REF_X] citations:\n"
                    f"{uncited_list}\n"
                    "Revise the report so every factual claim cites a valid [^REF_X] from SOURCES CATALOGUE, "
                    "or remove any claim that cannot be grounded in RETRIEVED FINDINGS.\n\n"
                    f"<<<DRAFT_TO_REPAIR>>>\n{sanitized_report}\n<<<END_DRAFT>>>"
                )
                repair_res = await service.generate_text(
                    prompt=repair_prompt,
                    system_instruction=SYNTHESIZER_SYSTEM_PROMPT,
                    temperature=0.1,
                    budget=active_budget,
                )
                in_tokens_delta += repair_res.input_tokens
                out_tokens_delta += repair_res.output_tokens
                total_tokens_delta += repair_res.total_tokens

                audit_result = audit_report_citations(
                    report_markdown=repair_res.data,
                    sources=sources,
                    check_uncited=True,
                )
                sanitized_report = audit_result.sanitized_report
            except BudgetExhaustedError:
                raise
            except Exception as repair_exc:
                logger.warning("⚠️ CitationGuard repair pass skipped due to error: %s", repair_exc)

        if not disable_citation_guard and audit_result.uncited_claim_sentences:
            logger.warning(
                "🛡️ CitationGuard: Pruning %d remaining uncited factual sentence(s)",
                len(audit_result.uncited_claim_sentences),
            )
            sanitized_report = prune_uncited_claim_sentences(
                sanitized_report,
                audit_result.uncited_claim_sentences,
            )

        # Step 4: Verify live links / DOIs for cited sources (when enabled or injected)
        should_verify_links = (
            False
            if disable_citation_guard
            else (
                verify_links
                if verify_links is not None
                else (verify_links_fn is not None or settings.enable_live_citation_link_check)
            )
        )
        link_status: dict[str, bool] = {}
        dead_link_source_ids: list[str] = []

        if should_verify_links and sources:
            cited_ids = extract_inline_citations(sanitized_report)
            cited_sources = [s for s in sources if s.source_id in cited_ids]
            if cited_sources:
                link_checker = verify_links_fn or verify_all_source_links
                link_status = await link_checker(cited_sources)
                dead_link_source_ids = sorted(
                    sid for sid, alive in link_status.items() if not alive
                )
                if dead_link_source_ids:
                    logger.warning(
                        "🛡️ CitationGuard: Stripping dead-link citations: %s",
                        dead_link_source_ids,
                    )
                    sanitized_report = strip_dead_link_citations(
                        sanitized_report,
                        dead_link_source_ids,
                    )

        total_cited_pre = audit_result.total_citations
        valid_after_links_pre = max(0, audit_result.valid_citations_count - len(dead_link_source_ids))
        pre_guard_validity_rate = (
            round(valid_after_links_pre / total_cited_pre, 4)
            if total_cited_pre > 0
            else 1.0
        )

        # Post-guardrail citation validity on the actual emitted report
        final_cited_ids = extract_inline_citations(sanitized_report)
        valid_live_ids = {s.source_id for s in sources} - set(dead_link_source_ids)
        final_valid_count = sum(1 for cid in final_cited_ids if cid in valid_live_ids)
        validity_rate = (
            round(final_valid_count / len(final_cited_ids), 4)
            if final_cited_ids
            else 1.0
        )

        citation_audit_summary: dict[str, Any] = {
            "total_citations": len(final_cited_ids),
            "valid_citations_count": final_valid_count,
            "pre_guard_total_citations": total_cited_pre,
            "pre_guard_citation_validity_rate": pre_guard_validity_rate,
            "hallucinated_source_ids": audit_result.hallucinated_source_ids,
            "dead_link_source_ids": dead_link_source_ids,
            "uncited_claim_sentences_pruned": len(audit_result.uncited_claim_sentences),
            "unverified_evidence_count": len(unverified_evidence_claims),
            "link_status": link_status,
            "citation_validity_rate": validity_rate,
            "is_valid": (
                validity_rate >= 1.0
                and not audit_result.uncited_claim_sentences
            ),
        }

        logger.info(
            "📝 Synthesizer: Generated report (%d chars, %d/%d final valid citations, %d hallucinated pruned, "
            "%d dead links stripped, %d uncited pruned)",
            len(sanitized_report),
            final_valid_count,
            len(final_cited_ids),
            len(audit_result.hallucinated_source_ids),
            len(dead_link_source_ids),
            len(audit_result.uncited_claim_sentences),
        )

        return {
            "report": sanitized_report,
            "report_draft": sanitized_report,
            "citation_audit": citation_audit_summary,
            "status": "WAITING_REPORT_APPROVAL",
            "tokens_used": state.get("tokens_used", 0) + total_tokens_delta,
            "input_tokens": state.get("input_tokens", 0) + in_tokens_delta,
            "output_tokens": state.get("output_tokens", 0) + out_tokens_delta,
        }

    except BudgetExhaustedError as exc:
        err_msg = f"Synthesizer stopped by SessionBudget: {str(exc)}"
        logger.error("❌ %s", err_msg)
        return {
            "status": "FAILED",
            "tokens_used": state.get("tokens_used", 0) + total_tokens_delta,
            "input_tokens": state.get("input_tokens", 0) + in_tokens_delta,
            "output_tokens": state.get("output_tokens", 0) + out_tokens_delta,
            "errors": [err_msg],
        }
    except Exception as exc:
        err_msg = f"Synthesizer failed: {str(exc)}"
        logger.error("❌ %s", err_msg)
        return {
            "status": "FAILED",
            "errors": [err_msg],
        }
