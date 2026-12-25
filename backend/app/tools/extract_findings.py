"""
Tool: extract_key_findings — Structured finding extraction via LLMService (W3-7).

Extracts key findings, entities, and citations from document chunks:
- Uses versioned prompts in `app/prompts/extract_findings_v1.py`
- Anti-prompt injection delimiters (Rule 5)
- Verifies that `finding.evidence` actually exists in document text (Rule 1 & DoD)
- Deterministically maps findings to verified `source_ids`
- Routes through `llm_service` with `SessionBudget` tracking
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from typing import Any

from app.models.budget import BudgetExhaustedError, SessionBudget
from app.models.schemas import ExtractedFinding, ExtractedKnowledge
from app.prompts.extract_findings_v1 import (
    EXTRACT_FINDINGS_SYSTEM_PROMPT_V1,
    EXTRACT_FINDINGS_USER_PROMPT_V1,
)
from app.services.llm_service import LLMService, llm_service

logger = logging.getLogger(__name__)

_MAX_DOCUMENT_CHARS = 15_000


def _normalize_text_for_matching(text: str) -> str:
    """Normalize whitespace and lowercase for fuzzy verbatim substring checks."""
    return re.sub(r"\s+", " ", text).strip().lower()


def is_evidence_grounded_in_text(evidence: str, document_text: str) -> bool:
    """
    Check if the extracted evidence quote is physically present in the source document.
    Enforces Rule 1: No Citation, No Claim.
    """
    clean_ev = _normalize_text_for_matching(evidence)
    if not clean_ev or len(clean_ev) < 5:
        return False
    clean_doc = _normalize_text_for_matching(document_text)
    return clean_ev in clean_doc


async def extract_key_findings(
    document_text: str,
    research_question: str,
    source_ids: list[str] | None = None,
    budget: SessionBudget | None = None,
    strict_grounding: bool = True,
    source_chunks: Sequence[dict[str, Any]] | None = None,
    usage_out: dict[str, int] | None = None,
    *,
    llm: LLMService | None = None,
) -> ExtractedKnowledge:
    """
    Extract structured knowledge from document text using Gemini structured output.

    Args:
        document_text: Document content chunk (truncated to 15,000 chars).
        research_question: Contextual research question.
        source_ids: Known reference IDs for single-document extraction (e.g. ['REF_1']).
        budget: Optional SessionBudget for token auditing.
        strict_grounding: If True, filters out findings whose evidence is not found in document.
        source_chunks: Optional multi-source chunk records (`[{"source_id": ..., "content": ...}]`)
            for exact per-finding source attribution.
        usage_out: Optional mutable dict populated with `input_tokens`, `output_tokens`, `total_tokens`.

    Returns:
        Validated ExtractedKnowledge.
    """
    truncated_text = document_text[:_MAX_DOCUMENT_CHARS]
    if not truncated_text.strip():
        return ExtractedKnowledge(findings=[], entities=[], citations=[])

    user_prompt = EXTRACT_FINDINGS_USER_PROMPT_V1.format(
        research_question=research_question,
        document_text=truncated_text,
    )

    try:
        service = llm or llm_service
        result = await service.generate_structured(
            prompt=user_prompt,
            response_schema=ExtractedKnowledge,
            system_instruction=EXTRACT_FINDINGS_SYSTEM_PROMPT_V1,
            temperature=0.0,
            budget=budget,
        )
        if usage_out is not None:
            usage_out["input_tokens"] = usage_out.get("input_tokens", 0) + result.input_tokens
            usage_out["output_tokens"] = usage_out.get("output_tokens", 0) + result.output_tokens
            usage_out["total_tokens"] = usage_out.get("total_tokens", 0) + result.total_tokens

        raw_knowledge: ExtractedKnowledge = result.data

        validated_findings: list[ExtractedFinding] = []

        if source_chunks:
            chunk_pairs = [
                (
                    str(c.get("source_id") or "").strip(),
                    str(c.get("content") or c.get("text") or ""),
                )
                for c in source_chunks
            ]
            fallback_chunk_sids = list(
                dict.fromkeys(sid for sid, _ in chunk_pairs if sid and sid != "UNKNOWN")
            )

            for finding in raw_knowledge.findings:
                matched_sids = list(
                    dict.fromkeys(
                        sid
                        for sid, chunk_text in chunk_pairs
                        if sid
                        and sid != "UNKNOWN"
                        and is_evidence_grounded_in_text(finding.evidence, chunk_text)
                    )
                )
                if matched_sids:
                    finding.source_ids = matched_sids
                    validated_findings.append(finding)
                elif not strict_grounding:
                    finding.source_ids = fallback_chunk_sids or source_ids or ["REF_UNKNOWN"]
                    validated_findings.append(finding)
                else:
                    logger.warning(
                        "Rule 1 violation discarded: evidence not found in any source chunk: %r",
                        finding.evidence[:80],
                    )
        else:
            assigned_source_ids = source_ids or ["REF_UNKNOWN"]
            for finding in raw_knowledge.findings:
                # Deterministically bind to verified source origin
                finding.source_ids = assigned_source_ids

                # Grounding check: verify evidence string is inside source document
                if strict_grounding and not is_evidence_grounded_in_text(finding.evidence, truncated_text):
                    logger.warning(
                        "Rule 1 violation discarded: evidence not found in document: %r",
                        finding.evidence[:80],
                    )
                    continue

                validated_findings.append(finding)

        logger.info(
            "extract_key_findings -> %d verified findings (%d raw), %d entities",
            len(validated_findings),
            len(raw_knowledge.findings),
            len(raw_knowledge.entities),
        )

        return ExtractedKnowledge(
            findings=validated_findings,
            entities=raw_knowledge.entities,
            citations=raw_knowledge.citations,
        )

    except BudgetExhaustedError:
        raise
    except Exception as exc:
        logger.error("Finding extraction failed: %s", exc)
        return ExtractedKnowledge(findings=[], entities=[], citations=[])
