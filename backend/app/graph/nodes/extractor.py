"""
Node 4: Finding Extractor
Queries Qdrant for relevant chunks per sub-question, then extracts structured
findings (Claim, Evidence, Source_ID) with anti-injection wrappers and ground truth verification.

Spec compliance:
- docs/spec/00_overview.md (No Citation, No Claim)
- docs/spec/01_use_cases.md (UC-06)
- docs/plan.md (W3-7, W4-1, W4-2)
"""

import logging
from collections.abc import Callable
from typing import Any

from langchain_core.runnables import RunnableConfig

from app.graph.state import DeepResearchState
from app.models.budget import BudgetExhaustedError, SessionBudget, resolve_session_budget
from app.models.schemas import Entity, ExtractedFinding
from app.services.qdrant_service import QdrantService
from app.services.qdrant_service import qdrant_service as default_qdrant_service
from app.tools.extract_findings import extract_key_findings as default_extract_key_findings

logger = logging.getLogger(__name__)


async def extractor_node(
    state: DeepResearchState,
    config: RunnableConfig | None = None,
    *,
    qdrant: QdrantService | None = None,
    extract_findings_fn: Callable[..., Any] | None = None,
    budget: SessionBudget | None = None,
) -> dict[str, Any]:
    """
    For each active sub-question (or reflection gap on loop > 0), retrieve relevant
    chunks from Qdrant, then extract structured findings with deterministic source attribution,
    Knowledge Graph entities, and full token budget tracking.
    """
    if state.get("status") in ("FAILED", "CANCELLED"):
        return {}

    logger.info("🔬 Extractor: Extracting key findings from vector knowledge base...")

    session_id = state.get("session_id", "default_session")
    research_question = state.get("normalized_topic") or state.get("research_question", "")
    sub_questions = state.get("research_plan", [])
    loop_count = state.get("loop_count", 0)
    gaps = state.get("knowledge_gaps", [])

    active_budget = resolve_session_budget(state, config, budget)
    vector_db = qdrant or default_qdrant_service
    extract_fn = extract_findings_fn or default_extract_key_findings

    # On loop 2+ or bounded targeted re-search, focus extraction strictly on new knowledge gaps
    if (loop_count > 0 or state.get("targeted_re_search_active", False)) and gaps:
        query_texts = [gap.suggested_query for gap in gaps if gap.suggested_query.strip()]
    else:
        query_texts = [sq.question for sq in sub_questions if sq.question.strip()]

    all_findings: list[ExtractedFinding] = []
    all_entities: list[Entity] = []
    errors: list[str] = []
    in_tokens_delta = 0
    out_tokens_delta = 0
    total_tokens_delta = 0

    try:
        active_budget.check_hard_limits()

        for query_text in query_texts:
            try:
                # Retrieve relevant chunks with session isolation
                chunks = await vector_db.search(
                    session_id=session_id,
                    query_text=query_text,
                    top_k=5,
                )

                if not chunks:
                    logger.info(f"Extractor: No chunks found in Qdrant for query '{query_text}'")
                    continue

                # Build formatted context with explicit source boundaries
                context_blocks = []
                chunk_source_ids: list[str] = []
                for c in chunks:
                    sid = str(c.get("source_id") or "UNKNOWN").strip()
                    text = str(c.get("content") or c.get("text") or "")
                    context_blocks.append(f"[Source: {sid}]\n{text}")
                    if sid and sid != "UNKNOWN" and sid not in chunk_source_ids:
                        chunk_source_ids.append(sid)

                context = "\n\n---\n\n".join(context_blocks)
                usage: dict[str, int] = {}

                knowledge = await extract_fn(
                    document_text=context,
                    research_question=f"{research_question}\nSub-question: {query_text}",
                    source_ids=chunk_source_ids or None,
                    source_chunks=chunks,
                    budget=active_budget,
                    usage_out=usage,
                )

                in_tokens_delta += usage.get("input_tokens", 0)
                out_tokens_delta += usage.get("output_tokens", 0)
                total_tokens_delta += usage.get("total_tokens", 0)

                all_findings.extend(knowledge.findings)
                all_entities.extend(knowledge.entities)

                logger.info(
                    f"🔬 Extractor: '{query_text[:40]}...' -> "
                    f"{len(knowledge.findings)} findings, {len(knowledge.entities)} entities"
                )

            except BudgetExhaustedError:
                raise
            except Exception as exc:
                err_msg = f"Extraction failed for '{query_text}': {str(exc)}"
                logger.error(f"❌ {err_msg}")
                errors.append(err_msg)

    except BudgetExhaustedError as exc:
        err_msg = f"Extractor stopped by SessionBudget: {str(exc)}"
        logger.error(f"❌ {err_msg}")
        return {
            "findings": all_findings,
            "extracted_findings": all_findings,
            "entities": all_entities,
            "tokens_used": state.get("tokens_used", 0) + total_tokens_delta,
            "input_tokens": state.get("input_tokens", 0) + in_tokens_delta,
            "output_tokens": state.get("output_tokens", 0) + out_tokens_delta,
            "status": "FAILED",
            "errors": [*errors, err_msg],
        }

    logger.info(
        f"🔬 Extractor: Total new findings extracted: {len(all_findings)}, "
        f"entities: {len(all_entities)}, tokens: +{total_tokens_delta}"
    )

    return {
        "findings": all_findings,
        "extracted_findings": all_findings,
        "entities": all_entities,
        "tokens_used": state.get("tokens_used", 0) + total_tokens_delta,
        "input_tokens": state.get("input_tokens", 0) + in_tokens_delta,
        "output_tokens": state.get("output_tokens", 0) + out_tokens_delta,
        "status": "REFLECTING",
        "errors": errors,
    }
