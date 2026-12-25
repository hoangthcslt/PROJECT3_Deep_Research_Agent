"""
Node 7: Report Synthesizer
Synthesizes a 5-section Markdown research survey strictly grounded in retrieved findings,
using inline citations [^REF_X]. Passes draft through Citation Guardrail to prune hallucinated citations.
Supports v1.1 Surgical Section Rewrite, deterministic Python References, draft_history snapshots,
Graceful Budget Fallback on rewrite, and bilingual output (`output_language: auto|vi|en`).

Spec compliance:
- docs/spec/00_overview.md (No Citation, No Claim; 5 sections)
- docs/spec/01_use_cases.md (UC-07, UC-14)
- docs/plan.md (W4-2, W4-5, W4-8)
- docs/implementation_plan_v1_1.md (P4 — Mục 5, 6, 7, 8)
- Rule 2: LLM synthesis only; interrupt() is in report_review node.
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from langchain_core.runnables import RunnableConfig

from app.config import settings
from app.graph.state import DeepResearchState
from app.guardrails.citation_guard import (
    audit_report_citations,
    extract_inline_citations,
    prune_uncited_claim_sentences,
    strip_dead_link_citations_with_stats,
    verify_all_source_links,
    verify_evidence_in_documents,
)
from app.models.budget import BudgetExhaustedError, SessionBudget, resolve_session_budget
from app.prompts.synthesizer_v2 import (
    SYNTHESIZER_SYSTEM_PROMPT,
    build_section_rewrite_prompt,
    build_synthesizer_prompt,
)
from app.services.llm_service import LLMService
from app.services.llm_service import llm_service as default_llm_service
from app.services.report_sections import (
    ParsedReport,
    extract_rewritten_sections,
    map_section_labels_to_numbers,
    reassemble_report,
    rebuild_report_references,
    resolve_output_language,
    split_report_sections,
)

logger = logging.getLogger(__name__)

MIN_TOKENS_FOR_REPAIR_PASS = 8_000


def _summarize_locked_sections(parsed: ParsedReport, target_numbers: set[int]) -> str:
    """Create a 2-3 line gist of untouched sections to keep narrative transitions coherent."""
    lines: list[str] = []
    for sec in parsed.sections:
        if sec.number == 5 or sec.number in target_numbers:
            continue
        snippet = " ".join(sec.body.strip().split())[:220]
        if len(sec.body.strip()) > 220:
            snippet = snippet.rstrip() + "..."
        lines.append(f"- {sec.heading_line}: {snippet}")
    return "\n".join(lines)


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
    Synthesize or surgically revise the 5-section research report and enforce Citation Guardrail:
    1. Verify finding evidence against ingested documents (when documents exist).
    2. Generate full 5-section survey OR Surgical Section Rewrite for selected sections `1..4`.
    3. Strip hallucinated `[^REF_X]` citations.
    4. Repair (max 1 pass when remaining_tokens >= 8,000) or deterministically prune uncited claims.
    5. Optionally verify live HTTP/DOI accessibility of cited sources and strip dead links.
    6. Deterministically rebuild Section 5 (References) in Python (0 orphan citations).
    7. Append snapshot to `draft_history` and gracefully fall back to `previous_draft` on rewrite budget exhaustion.
    """
    if state.get("status") in ("FAILED", "CANCELLED"):
        return {}

    logger.info("📝 Synthesizer: Generating structured research survey...")

    research_question = state.get("normalized_topic") or state.get("research_question", "")
    findings = list(state.get("findings") or state.get("extracted_findings") or [])
    sources = list(state.get("sources") or state.get("sources_found") or [])
    documents = list(state.get("documents") or state.get("documents_read") or [])
    user_feedback = state.get("review_feedback") or state.get("user_feedback")
    rewrite_sections = list(state.get("rewrite_sections") or [])
    previous_draft = state.get("report_draft") or state.get("report")
    targeted_re_search_active = bool(state.get("targeted_re_search_active", False))
    effective_lang = resolve_output_language(
        state.get("output_language", "auto"),
        state.get("research_question", "") or research_question,
    )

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

    findings_blocks = []
    for idx, f in enumerate(grounded_findings, start=1):
        sources_str = "".join([f"[^{sid}]" for sid in f.source_ids])
        findings_blocks.append(
            f"Finding {idx} [EXACT CITATION TAGS TO USE: {sources_str}]:\n"
            f"  Claim: {f.claim} {sources_str}\n"
            f"  Evidence: {f.evidence} {sources_str}\n"
        )
    findings_context = "\n".join(findings_blocks)

    # Determine Surgical Section Rewrite vs Full Synthesis/Rewrite
    is_rewrite = bool(user_feedback and previous_draft)
    parsed_prev: ParsedReport | None = split_report_sections(previous_draft) if previous_draft else None
    requested_nums = map_section_labels_to_numbers(rewrite_sections) if is_rewrite else []
    prev_sec_map = parsed_prev.section_map() if parsed_prev is not None else {}
    active_target_nums = [n for n in requested_nums if n in prev_sec_map]
    use_surgical = bool(is_rewrite and parsed_prev is not None and active_target_nums)

    if use_surgical and parsed_prev is not None:
        target_md = "\n\n".join(
            f"{prev_sec_map[n].heading_line}\n{prev_sec_map[n].body}".strip()
            for n in active_target_nums
        )
        target_labels = [prev_sec_map[n].heading_line.lstrip("# ").strip() for n in active_target_nums]
        locked_summary = _summarize_locked_sections(parsed_prev, set(active_target_nums))
        user_prompt = build_section_rewrite_prompt(
            research_question=research_question,
            findings_context=findings_context,
            sources_catalog=sources_catalog,
            user_feedback=str(user_feedback),
            target_sections_markdown=target_md,
            target_section_labels=target_labels,
            locked_context_summary=locked_summary,
            output_language=effective_lang,
        )
    else:
        user_prompt = build_synthesizer_prompt(
            research_question=research_question,
            findings_context=findings_context,
            sources_catalog=sources_catalog,
            user_feedback=user_feedback,
            rewrite_sections=rewrite_sections or None,
            previous_draft=previous_draft,
            coverage_score=state.get("coverage_score"),
            reflection_summary=state.get("reflection_summary"),
            output_language=effective_lang,
        )

    in_tokens_delta = 0
    out_tokens_delta = 0
    total_tokens_delta = 0

    def _graceful_rewrite_fallback(warning_text: str) -> dict[str, Any]:
        logger.warning("🛡️ Synthesizer graceful rewrite fallback: %s", warning_text)
        return {
            "report": previous_draft,
            "report_draft": previous_draft,
            "rewrite_warning": warning_text,
            "targeted_re_search_active": False,
            "targeted_re_search_queries": [],
            "targeted_new_source_ids": [],
            "status": "WAITING_REPORT_APPROVAL",
            "tokens_used": state.get("tokens_used", 0) + total_tokens_delta,
            "input_tokens": state.get("input_tokens", 0) + in_tokens_delta,
            "output_tokens": state.get("output_tokens", 0) + out_tokens_delta,
            "errors": [warning_text],
        }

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
        raw_output = llm_res.data

        # Step 2 & 3: Audit citations + repair/prune (keeping locked sections immutable in surgical mode)
        if use_surgical and parsed_prev is not None:
            extracted_updates = extract_rewritten_sections(raw_output, active_target_nums, prev_sec_map)
            if not extracted_updates:
                # Fallback to auditing raw_output as full report if LLM ignored surgical format
                use_surgical = False

        if use_surgical and parsed_prev is not None:
            sanitized_updates: dict[int, str] = {}
            all_hallucinated: list[str] = []
            all_uncited: list[str] = []
            pre_total_cites = 0
            pre_valid_cites = 0

            for sec_num, sec_md in extracted_updates.items():
                sec_audit = audit_report_citations(
                    report_markdown=sec_md,
                    sources=sources,
                    check_uncited=True,
                )
                sec_clean = sec_md if disable_citation_guard else sec_audit.sanitized_report

                if not disable_citation_guard and sec_audit.uncited_claim_sentences and sources:
                    if active_budget.remaining_tokens >= MIN_TOKENS_FOR_REPAIR_PASS:
                        try:
                            active_budget.check_hard_limits()
                            uncited_list = "\n".join(
                                f"- {s}" for s in sec_audit.uncited_claim_sentences[:8]
                            )
                            repair_prompt = (
                                f"{user_prompt}\n\n"
                                "[CITATION GUARDRAIL REPAIR]\n"
                                "The following factual sentences lacked inline [^REF_X] citations:\n"
                                f"{uncited_list}\n"
                                "Revise ONLY this section so every factual claim cites a valid [^REF_X] from SOURCES CATALOGUE, "
                                "or remove any claim that cannot be grounded in RETRIEVED FINDINGS.\n\n"
                                f"<<<DRAFT_TO_REPAIR>>>\n{sec_clean}\n<<<END_DRAFT>>>"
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

                            repaired_map = extract_rewritten_sections(
                                repair_res.data, [sec_num], prev_sec_map
                            )
                            repaired_md = repaired_map.get(sec_num, sec_clean)
                            sec_audit = audit_report_citations(
                                report_markdown=repaired_md,
                                sources=sources,
                                check_uncited=True,
                            )
                            sec_clean = sec_audit.sanitized_report
                        except BudgetExhaustedError:
                            logger.warning(
                                "🛡️ CitationGuard repair pass skipped due to budget exhaustion; pruning uncited sentences."
                            )
                        except Exception as repair_exc:
                            logger.warning(
                                "⚠️ CitationGuard repair pass skipped due to error: %s", repair_exc
                            )
                    else:
                        logger.info(
                            "🛡️ CitationGuard: Remaining tokens (%d < %d); using deterministic prune instead of LLM repair.",
                            active_budget.remaining_tokens,
                            MIN_TOKENS_FOR_REPAIR_PASS,
                        )

                if not disable_citation_guard and sec_audit.uncited_claim_sentences:
                    sec_clean = prune_uncited_claim_sentences(
                        sec_clean,
                        sec_audit.uncited_claim_sentences,
                    )

                sanitized_updates[sec_num] = sec_clean
                all_hallucinated.extend(sec_audit.hallucinated_source_ids)
                all_uncited.extend(sec_audit.uncited_claim_sentences)
                pre_total_cites += sec_audit.total_citations
                pre_valid_cites += sec_audit.valid_citations_count

            sanitized_report = reassemble_report(
                parsed_prev,
                sanitized_updates,
                sources,
                language=effective_lang,
            )
            hallucinated_ids = sorted(set(all_hallucinated))
            uncited_sentences = all_uncited
            total_cited_pre = pre_total_cites
            valid_cited_pre = pre_valid_cites
        else:
            audit_result = audit_report_citations(
                report_markdown=raw_output,
                sources=sources,
                check_uncited=True,
            )
            sanitized_report = raw_output if disable_citation_guard else audit_result.sanitized_report

            if not disable_citation_guard and audit_result.uncited_claim_sentences and sources:
                if active_budget.remaining_tokens >= MIN_TOKENS_FOR_REPAIR_PASS:
                    try:
                        active_budget.check_hard_limits()
                        uncited_list = "\n".join(
                            f"- {s}" for s in audit_result.uncited_claim_sentences[:8]
                        )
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
                        if previous_draft:
                            return _graceful_rewrite_fallback(
                                "Ngân sách token chạm ngưỡng khi kiểm định bản sửa; giữ nguyên bản nháp hợp lệ trước đó."
                            )
                        logger.warning(
                            "🛡️ CitationGuard repair pass hit budget on initial draft; falling back to deterministic prune."
                        )
                    except Exception as repair_exc:
                        logger.warning(
                            "⚠️ CitationGuard repair pass skipped due to error: %s", repair_exc
                        )
                else:
                    logger.info(
                        "🛡️ CitationGuard: Remaining tokens (%d < %d); using deterministic prune instead of LLM repair.",
                        active_budget.remaining_tokens,
                        MIN_TOKENS_FOR_REPAIR_PASS,
                    )

            if not disable_citation_guard and audit_result.uncited_claim_sentences:
                logger.warning(
                    "🛡️ CitationGuard: Pruning %d remaining uncited factual sentence(s)",
                    len(audit_result.uncited_claim_sentences),
                )
                sanitized_report = prune_uncited_claim_sentences(
                    sanitized_report,
                    audit_result.uncited_claim_sentences,
                )

            hallucinated_ids = list(audit_result.hallucinated_source_ids)
            uncited_sentences = list(audit_result.uncited_claim_sentences)
            total_cited_pre = audit_result.total_citations
            valid_cited_pre = audit_result.valid_citations_count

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
        dead_link_sentences_pruned = 0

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
                        "🛡️ CitationGuard: Stripping dead-link citations & pruning now-uncited claims: %s",
                        dead_link_source_ids,
                    )
                    sanitized_report, dead_link_sentences_pruned = (
                        strip_dead_link_citations_with_stats(
                            sanitized_report,
                            dead_link_source_ids,
                        )
                    )

        # Step 5: Deterministically rebuild Section 5 (References) in Python (0 orphan citations)
        if not disable_citation_guard and sources:
            sanitized_report = rebuild_report_references(
                sanitized_report,
                sources,
                language=effective_lang,
            )

        post_uncited_count = 0
        if not disable_citation_guard and sources:
            post_audit = audit_report_citations(
                report_markdown=sanitized_report,
                sources=sources,
                check_uncited=True,
            )
            post_uncited_count = len(post_audit.uncited_claim_sentences)

        valid_after_links_pre = max(0, valid_cited_pre - len(dead_link_source_ids))
        pre_guard_validity_rate = (
            round(valid_after_links_pre / total_cited_pre, 4)
            if total_cited_pre > 0
            else 1.0
        )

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
            "hallucinated_source_ids": hallucinated_ids,
            "dead_link_source_ids": dead_link_source_ids,
            "dead_link_sentences_pruned": dead_link_sentences_pruned,
            "uncited_claim_sentences_pruned": len(uncited_sentences) + dead_link_sentences_pruned,
            "remaining_uncited_claim_sentences": post_uncited_count,
            "unverified_evidence_count": len(unverified_evidence_claims),
            "link_status": link_status,
            "citation_validity_rate": validity_rate,
            "is_valid": (
                validity_rate >= 1.0
                and not uncited_sentences
                and dead_link_sentences_pruned == 0
                and post_uncited_count == 0
            ),
        }

        # Step 6: Append immutable snapshot to draft_history
        history = list(state.get("draft_history") or [])
        version_num = len(history)
        entry_mode = (
            "re_search"
            if targeted_re_search_active
            else ("rewrite_only" if is_rewrite else "initial")
        )
        history.append(
            {
                "version": version_num,
                "markdown": sanitized_report,
                "citation_audit": citation_audit_summary,
                "coverage_score": float(state.get("coverage_score", 0.0)),
                "feedback": str(user_feedback) if is_rewrite and user_feedback else None,
                "sections": list(rewrite_sections) if is_rewrite else [],
                "mode": entry_mode,
                "language": effective_lang,
                "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            }
        )

        logger.info(
            "📝 Synthesizer: Generated v%d (%s, %d chars, %d/%d valid citations, %d hallucinated pruned, "
            "%d dead links stripped (%d sentences pruned), %d uncited pruned)",
            version_num,
            "surgical" if use_surgical else entry_mode,
            len(sanitized_report),
            final_valid_count,
            len(final_cited_ids),
            len(hallucinated_ids),
            len(dead_link_source_ids),
            dead_link_sentences_pruned,
            len(uncited_sentences),
        )

        return {
            "report": sanitized_report,
            "report_draft": sanitized_report,
            "citation_audit": citation_audit_summary,
            "draft_history": history,
            "rewrite_warning": None,
            "targeted_re_search_active": False,
            "targeted_re_search_queries": [],
            "targeted_new_source_ids": [],
            "report_language": effective_lang,
            "status": "WAITING_REPORT_APPROVAL",
            "tokens_used": state.get("tokens_used", 0) + total_tokens_delta,
            "input_tokens": state.get("input_tokens", 0) + in_tokens_delta,
            "output_tokens": state.get("output_tokens", 0) + out_tokens_delta,
        }

    except BudgetExhaustedError as exc:
        if previous_draft:
            return _graceful_rewrite_fallback(
                f"Không thể hoàn tất lượt viết lại do chạm ngân sách phiên ({exc}). "
                "Hệ thống đã giữ nguyên bản nháp hợp lệ trước đó để bạn phê duyệt hoặc xuất báo cáo."
            )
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
        if previous_draft:
            return _graceful_rewrite_fallback(
                f"Không thể hoàn tất lượt viết lại do lỗi LLM ({exc}). "
                "Hệ thống đã giữ nguyên bản nháp hợp lệ trước đó để bạn phê duyệt hoặc xuất báo cáo."
            )
        err_msg = f"Synthesizer failed: {str(exc)}"
        logger.error("❌ %s", err_msg)
        return {
            "status": "FAILED",
            "errors": [err_msg],
        }
