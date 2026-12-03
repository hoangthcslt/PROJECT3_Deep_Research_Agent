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
from app.models.schemas import AuthorInfo
from app.services.neo4j_service import Neo4jService
from app.services.neo4j_service import neo4j_service as default_neo4j_service

logger = logging.getLogger(__name__)


async def kg_builder_node(
    state: DeepResearchState,
    *,
    neo4j: Neo4jService | None = None,
) -> dict[str, Any]:
    """
    Build Neo4j knowledge graph (Source, Author, Finding, Concept) with strict
    session_id scoping and idempotent MERGE semantics.
    Fault-tolerant: errors are logged without failing the research pipeline.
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
    entities = list(state.get("entities") or [])
    documents = list(state.get("documents") or state.get("documents_read") or [])

    logger.info(
        "🕸️ KG Builder: Building graph for session '%s' (%d sources, %d findings, %d entities)...",
        session_id,
        len(sources),
        len(findings),
        len(entities),
    )

    triplets_created = 0
    errors: list[str] = []

    # Build quick lookup text per source to link Concept nodes via [:DISCUSSES]
    source_text_by_id: dict[str, str] = {}
    for source in sources:
        parts = [source.title or "", source.content_snippet or ""]
        source_text_by_id[source.source_id] = " ".join(parts).lower()
    for doc in documents:
        sid = str(doc.get("source_id") or "")
        if sid:
            extra = str(doc.get("content") or doc.get("full_text") or "").lower()
            source_text_by_id[sid] = f"{source_text_by_id.get(sid, '')} {extra}"

    try:
        # 1. Merge Source nodes and Author -> [:AUTHORED] -> Source edges (scoped by session_id)
        for source in sources:
            await service.merge_source_node(
                session_id=session_id,
                ref_id=source.source_id,
                title=source.title,
                url=source.url,
                year=source.year,
                source_type=source.source_type,
                citation_count=source.citation_count,
            )
            triplets_created += 1

            authors_to_link = (
                source.author_details
                if source.author_details
                else [AuthorInfo(name=a) for a in source.authors if a and a.strip()]
            )
            for author in authors_to_link:
                if not author.name.strip():
                    continue
                await service.merge_author_and_link(
                    session_id=session_id,
                    ref_id=source.source_id,
                    author_name=author.name,
                    author_id=author.author_id,
                )
                triplets_created += 1

        # 2. Merge Finding nodes and [:EXTRACTED_FROM] edges (scoped by session_id)
        known_source_ids = {s.source_id for s in sources}
        for idx, finding in enumerate(findings):
            finding_id = f"finding_{session_id}_{idx}"
            await service.merge_finding_node(
                session_id=session_id,
                finding_id=finding_id,
                claim=finding.claim,
                confidence=finding.confidence_score,
            )
            triplets_created += 1

            for source_id in finding.source_ids:
                if known_source_ids and source_id not in known_source_ids:
                    continue
                await service.link_finding_to_source(
                    finding_id=finding_id,
                    ref_id=source_id,
                    session_id=session_id,
                )
                triplets_created += 1

        # 3. Merge Concept nodes and Source -[:DISCUSSES]-> Concept edges
        for entity in entities:
            name = entity.name.strip()
            if not name:
                continue
            await service.merge_concept_node(
                name=name,
                description=entity.description or entity.type or "",
            )
            triplets_created += 1

            name_lower = name.lower()
            linked_sources: list[str] = [
                sid for sid, corpus in source_text_by_id.items() if name_lower in corpus
            ]
            # Also check findings mentioning this entity
            for finding in findings:
                if name_lower in finding.claim.lower() or name_lower in finding.evidence.lower():
                    for sid in finding.source_ids:
                        if sid in known_source_ids and sid not in linked_sources:
                            linked_sources.append(sid)

            for sid in linked_sources:
                await service.link_source_discusses_concept(
                    session_id=session_id,
                    ref_id=sid,
                    concept_name=name,
                )
                triplets_created += 1

        logger.info("🕸️ KG Builder: Successfully merged %d elements into Neo4j", triplets_created)

    except Exception as exc:
        err_msg = f"KG Builder encountered non-fatal error: {str(exc)}"
        logger.warning("⚠️ %s", err_msg)
        errors.append(err_msg)

    return {"errors": errors}
