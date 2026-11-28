"""
Node 5: Knowledge Graph Builder
Constructs Neo4j knowledge graph (Concept, Source, Author, Finding)
using idempotent MERGE operations. Pluggable: safely bypasses if ENABLE_NEO4J=False.

Spec compliance:
- docs/spec/00_overview.md (Pluggable Neo4j)
- docs/spec/02_data_and_api.md (Neo4j Schema & Constraints)
- docs/plan.md (W3-5, W4-2)
"""

from __future__ import annotations

import logging
from typing import Any

from app.config import settings
from app.graph.state import DeepResearchState
from app.services.neo4j_service import Neo4jService
from app.services.neo4j_service import neo4j_service as default_neo4j_service

logger = logging.getLogger(__name__)


async def kg_builder_node(
    state: DeepResearchState,
    *,
    neo4j: Neo4jService | None = None,
) -> dict[str, Any]:
    """
    Build Neo4j knowledge graph from sources and extracted findings.
    Idempotent and fault-tolerant: failure does not block the pipeline.
    """
    if state.get("status") in ("FAILED", "CANCELLED"):
        return {}

    service = neo4j or default_neo4j_service

    if not settings.enable_neo4j or not service.enabled:
        logger.info("🕸️ KG Builder: ENABLE_NEO4J is false; skipping graph creation")
        return {}

    session_id = state.get("session_id", "default_session")
    sources = list(state.get("sources") or state.get("sources_found") or [])
    findings = list(state.get("findings") or state.get("extracted_findings") or [])

    logger.info(f"🕸️ KG Builder: Building graph for session '{session_id}' with {len(sources)} sources and {len(findings)} findings...")

    triplets_created = 0
    errors: list[str] = []

    try:
        # 1. Create Paper / Source nodes
        for source in sources:
            await service.create_paper_node(
                paper_id=source.source_id,
                title=source.title,
                year=source.year,
                citations=source.citation_count,
                url=source.url,
                session_id=session_id,
            )
            triplets_created += 1

            # Create Author nodes and AUTHORED edges
            for author in source.authors:
                await service.create_author_and_link(
                    author_name=author,
                    paper_id=source.source_id,
                )
                triplets_created += 1

        # 2. Create Finding nodes and EXTRACTED_FROM edges
        for idx, finding in enumerate(findings):
            finding_id = f"finding_{session_id}_{idx}"
            await service.create_finding_node(
                finding_id=finding_id,
                claim=finding.claim,
                confidence=finding.confidence_score,
                session_id=session_id,
            )
            triplets_created += 1

            for source_id in finding.source_ids:
                await service.link_finding_to_source(
                    finding_id=finding_id,
                    source_id=source_id,
                )
                triplets_created += 1

        logger.info(f"🕸️ KG Builder: Successfully merged {triplets_created} elements into Neo4j")

    except Exception as exc:
        err_msg = f"KG Builder encountered non-fatal error: {str(exc)}"
        logger.warning(f"⚠️ {err_msg}")
        errors.append(err_msg)

    return {"errors": errors}
