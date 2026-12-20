"""
Node 7b (HITL 3): Report Review Node
Freezes execution via interrupt() to allow the user to review the drafted survey,
inspect quality audit metrics & version history, approve (with optional version rollback
or cached bilingual selection), or request rewrite (`rewrite_only` or 1-loop bounded `re_search`).

Spec compliance:
- docs/spec/00_overview.md (HITL 3 interrupt; max 2 rewrites)
- docs/spec/01_use_cases.md (UC-14)
- docs/implementation_plan_v1_1.md (P4 — Mục 6, 7, 8)
- Rule 2: Separate node with ZERO LLM invocation.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from langgraph.types import interrupt

from app.config import settings
from app.graph.state import DeepResearchState
from app.models.schemas import KnowledgeGap
from app.services.report_sections import detect_report_language

logger = logging.getLogger(__name__)

_FILLER_WORDS = {
    "vui", "lòng", "hãy", "thêm", "bổ", "sung", "viết", "lại", "phần", "mục", "báo", "cáo",
    "cho", "tôi", "của", "và", "các", "những", "một", "trong", "về", "hơn", "nhiều", "rõ",
    "please", "add", "more", "about", "rewrite", "section", "report", "the", "and", "for",
    "with", "from", "into", "that", "this", "need", "needs", "should", "could", "would",
}


def _extract_keywords(text: str, max_words: int) -> list[str]:
    tokens = re.findall(r"[A-Za-z0-9À-ỹ._-]+", text)
    picked: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        low = tok.lower().strip("._-")
        if len(low) < 2 or low in _FILLER_WORDS or low in seen:
            continue
        seen.add(low)
        picked.append(tok.strip("._-"))
        if len(picked) >= max_words:
            break
    return picked


def build_targeted_re_search_gaps(feedback: str, topic: str) -> list[KnowledgeGap]:
    """
    Deterministically turn HITL 3 user feedback + research topic into at most 2 targeted
    KnowledgeGap queries (1 academic + 1 web). Uses ZERO LLM calls (Rule 2).
    """
    topic_kw = _extract_keywords(topic, max_words=4)
    fb_kw = _extract_keywords(feedback, max_words=6)
    combined = list(dict.fromkeys([*topic_kw, *fb_kw]))
    if not combined:
        base_query = (feedback.strip() or topic.strip())[:120]
    else:
        base_query = " ".join(combined[:9])

    academic_query = " ".join(combined[:7]) if combined else base_query
    web_query = f"{base_query} benchmark paper" if len(combined) < 8 else base_query

    aspect = feedback.strip()[:180] or "Additional evidence requested in HITL 3"
    return [
        KnowledgeGap(
            missing_aspect=aspect,
            suggested_query=academic_query,
            target_source="academic",
        ),
        KnowledgeGap(
            missing_aspect=aspect,
            suggested_query=web_query,
            target_source="web",
        ),
    ]


async def report_review_node(state: DeepResearchState) -> dict[str, Any]:
    """
    HITL 3 node: interrupts execution and waits for user report approval,
    version rollback, rewrite_only, or bounded targeted re_search (0 LLM calls).
    """
    if state.get("status") in ("FAILED", "CANCELLED"):
        return {}

    draft = state.get("report_draft") or state.get("report") or ""
    rewrite_count = state.get("rewrite_count", 0)
    max_rewrites = state.get("max_rewrites", settings.max_rewrites)
    sources = list(state.get("sources") or state.get("sources_found") or [])
    draft_history = list(state.get("draft_history") or [])
    citation_audit = dict(state.get("citation_audit") or {})
    coverage_score = float(state.get("coverage_score", 0.0))
    rewrite_warning = state.get("rewrite_warning")
    tokens_used = int(state.get("tokens_used", 0))
    remaining_tokens = max(0, settings.session_token_budget - tokens_used)
    report_language = state.get("report_language") or detect_report_language(draft)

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
        "coverage_score": coverage_score,
        "citation_audit": citation_audit,
        "draft_history": draft_history,
        "rewrite_warning": rewrite_warning,
        "remaining_tokens": remaining_tokens,
        "report_language": report_language,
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
            "targeted_re_search_active": False,
            "status": "CANCELLED",
        }

    if action == "rewrite":
        feedback = str(user_response.get("feedback", "")).strip()
        sections = list(user_response.get("sections", []) or [])
        rewrite_mode = str(user_response.get("rewrite_mode") or "rewrite_only")

        if rewrite_count >= max_rewrites:
            logger.warning(
                f"HITL 3: Rewrite requested ({rewrite_count}) reached maximum allowed ({max_rewrites}). Auto-finalizing."
            )
            return {
                "report_approved": True,
                "final_report": draft,
                "targeted_re_search_active": False,
                "status": "COMPLETED",
                "errors": [f"Maximum rewrite limit ({max_rewrites}) reached; changes could not be applied."],
            }

        if rewrite_mode == "re_search":
            topic = state.get("normalized_topic") or state.get("research_question", "")
            targeted_gaps = build_targeted_re_search_gaps(feedback, topic)
            logger.info(
                "🔎 HITL 3: Launching bounded targeted re-search (%d queries, rewrite #%d)",
                len(targeted_gaps),
                rewrite_count + 1,
            )
            return {
                "targeted_re_search_active": True,
                "targeted_re_search_queries": [g.suggested_query for g in targeted_gaps],
                "knowledge_gaps": targeted_gaps,
                "review_feedback": feedback,
                "rewrite_sections": sections,
                "rewrite_count": rewrite_count + 1,
                "report_approved": False,
                "rewrite_warning": None,
                "status": "SEARCHING",
            }

        return {
            "targeted_re_search_active": False,
            "report_approved": False,
            "review_feedback": feedback,
            "rewrite_sections": sections,
            "rewrite_count": rewrite_count + 1,
            "rewrite_warning": None,
            "status": "SYNTHESIZING",
        }

    # Action is "approve" — supports optional version rollback and cached translated draft selection
    chosen_markdown = draft
    chosen_audit = citation_audit
    chosen_lang = report_language

    selected_version = user_response.get("selected_version")
    if selected_version is not None:
        try:
            target_ver = int(selected_version)
            for entry in draft_history:
                if int(entry.get("version", -1)) == target_ver and entry.get("markdown"):
                    chosen_markdown = str(entry["markdown"])
                    if isinstance(entry.get("citation_audit"), dict):
                        chosen_audit = dict(entry["citation_audit"])
                    if entry.get("language") in ("vi", "en"):
                        chosen_lang = str(entry["language"])
                    logger.info("⏪ HITL 3: Finalizing rolled-back draft version v%d", target_ver)
                    break
        except (TypeError, ValueError):
            pass

    selected_markdown = user_response.get("selected_markdown")
    if isinstance(selected_markdown, str) and selected_markdown.strip():
        chosen_markdown = selected_markdown
        if user_response.get("selected_language") in ("vi", "en"):
            chosen_lang = str(user_response["selected_language"])

    return {
        "report_approved": True,
        "final_report": chosen_markdown,
        "report": chosen_markdown,
        "report_draft": chosen_markdown,
        "citation_audit": chosen_audit,
        "report_language": chosen_lang,
        "targeted_re_search_active": False,
        "status": "COMPLETED",
    }
