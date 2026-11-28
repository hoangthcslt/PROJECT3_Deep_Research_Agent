"""
Node 4: Finding Extractor
Queries Qdrant for relevant chunks per sub-question, then extracts structured
findings (Claim, Evidence, Source_ID) with anti-injection wrappers and ground truth verification.

Spec compliance:
- docs/spec/00_overview.md (No Citation, No Claim)
- docs/spec/01_use_cases.md (UC-06)
- docs/plan.md (W3-7, W4-1, W4-2)
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from app.graph.state import DeepResearchState
from app.models.budget import SessionBudget
from app.models.schemas import ExtractedFinding
from app.services.qdrant_service import QdrantService
from app.services.qdrant_service import qdrant_service as default_qdrant_service
from app.tools.extract_findings import extract_key_findings as default_extract_key_findings

logger = logging.getLogger(__name__)


async def extractor_node(
    state: DeepResearchState,
    *,
    qdrant: QdrantService | None = None,
    extract_findings_fn: Callable[..., Any] | None = None,
    budget: SessionBudget | None = None,
) -> dict[str, Any]:
    """
    For each sub-question, retrieve relevant chunks from Qdrant,
    then extract structured findings with verified source attribution.
    """
    if state.get("status") in ("FAILED", "CANCELLED"):
        return {}

    logger.info("🔬 Extractor: Extracting key findings from vector knowledge base...")

    session_id = state.get("session_id", "default_session")
    research_question = state.get("research_question", "")
    sub_questions = state.get("research_plan", [])

    vector_db = qdrant or default_qdrant_service
    extract_fn = extract_findings_fn or default_extract_key_findings

    all_findings: list[ExtractedFinding] = []
    errors: list[str] = []

    for sq in sub_questions:
        try:
            # Retrieve relevant chunks with session isolation
            chunks = await vector_db.search(
                session_id=session_id,
                query_text=sq.question,
                top_k=5,
            )

            if not chunks:
                logger.info(f"Extractor: No chunks found in Qdrant for sub-question '{sq.question}'")
                continue

            # Build formatted context with explicit source boundaries
            context_blocks = []
            for c in chunks:
                sid = c.get("source_id", "UNKNOWN")
                text = c.get("content", "")
                context_blocks.append(f"[Source: {sid}]\n{text}")

            context = "\n\n---\n\n".join(context_blocks)

            knowledge = await extract_fn(
                document_text=context,
                research_question=f"{research_question}\nSub-question: {sq.question}",
                budget=budget,
            )

            for f in knowledge.findings:
                all_findings.append(f)

            logger.info(
                f"🔬 Extractor: '{sq.question[:40]}...' -> "
                f"{len(knowledge.findings)} findings, {len(knowledge.entities)} entities"
            )

        except Exception as exc:
            err_msg = f"Extraction failed for '{sq.question}': {str(exc)}"
            logger.error(f"❌ {err_msg}")
            errors.append(err_msg)

    logger.info(f"🔬 Extractor: Total new findings extracted: {len(all_findings)}")

    return {
        "findings": all_findings,
        "extracted_findings": all_findings,
        "status": "REFLECTING",
        "errors": errors,
    }
