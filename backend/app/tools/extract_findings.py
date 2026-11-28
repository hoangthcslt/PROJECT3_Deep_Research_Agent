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

from app.models.budget import SessionBudget
from app.models.schemas import ExtractedFinding, ExtractedKnowledge
from app.prompts.extract_findings_v1 import (
    EXTRACT_FINDINGS_SYSTEM_PROMPT_V1,
    EXTRACT_FINDINGS_USER_PROMPT_V1,
)
from app.services.llm_service import llm_service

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
) -> ExtractedKnowledge:
    """
    Extract structured knowledge from document text using Gemini structured output.

    Args:
        document_text: Document content chunk (truncated to 15,000 chars).
        research_question: Contextual research question.
        source_ids: Known reference IDs for this document (e.g. ['REF_1']).
        budget: Optional SessionBudget for token auditing.
        strict_grounding: If True, filters out findings whose evidence is not found in document.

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
        result = await llm_service.generate_structured(
            prompt=user_prompt,
            response_schema=ExtractedKnowledge,
            system_instruction=EXTRACT_FINDINGS_SYSTEM_PROMPT_V1,
            temperature=0.0,
            budget=budget,
        )
        raw_knowledge: ExtractedKnowledge = result.data

        assigned_source_ids = source_ids or ["REF_UNKNOWN"]
        validated_findings: list[ExtractedFinding] = []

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

    except Exception as exc:
        logger.error("Finding extraction failed: %s", exc)
        return ExtractedKnowledge(findings=[], entities=[], citations=[])
