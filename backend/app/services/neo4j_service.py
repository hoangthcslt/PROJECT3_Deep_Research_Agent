"""
Neo4j Graph Database Service for Mowsis Deep Research Agent (W3-5).

Manages Knowledge Graph operations:
- Pluggable via `ENABLE_NEO4J` (gracefully no-ops or returns `{enabled: False}`)
- Idempotent `MERGE` writes with `session_id` tagging (Rule 6)
- Constraints per spec 02 / Appendix A.2:
    - (s:Source) (session_id, ref_id) IS UNIQUE
    - (a:Author) author_id IS UNIQUE
    - (c:Concept) name IS UNIQUE
- Nodes: Concept, Source, Author, Finding
- Relationships: AUTHORED, CITES, DISCUSSES, EXTRACTED_FROM, SUPPORTS, CONTRADICTS
- Supports Neo4j Aura cloud database selection
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from neo4j import AsyncDriver, AsyncGraphDatabase

from app.config import settings

logger = logging.getLogger(__name__)


def compute_author_id(name: str, author_id: str | None = None) -> str:
    """Return explicit author_id or a deterministic hash of normalized name."""
    if author_id and author_id.strip():
        return author_id.strip()
    norm = " ".join(name.strip().lower().split())
    return f"auth_{hashlib.sha256(norm.encode('utf-8')).hexdigest()[:16]}"


class Neo4jService:
    """Manages Neo4j knowledge graph schema, idempotent ingestion, and session subgraphs."""

    def __init__(self, driver: AsyncDriver | None = None) -> None:
        self._driver: AsyncDriver | None = driver
        self.enabled: bool = settings.enable_neo4j
        self.database: str = settings.neo4j_database

    @property
    def driver(self) -> AsyncDriver | None:
        if not self.enabled:
            return None
        if self._driver is None:
            self._driver = AsyncGraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_user, settings.neo4j_password),
            )
        return self._driver

    async def initialize(self) -> None:
        """Create unique constraints and indexes (idempotent)."""
        if not self.enabled:
            logger.info("Neo4j is disabled (ENABLE_NEO4J=false). Skipping initialization.")
            return

        drv = self.driver
        if drv is None:
            return

        constraints = [
            "CREATE CONSTRAINT source_key IF NOT EXISTS FOR (s:Source) REQUIRE (s.session_id, s.ref_id) IS UNIQUE",
            "CREATE CONSTRAINT author_id IF NOT EXISTS FOR (a:Author) REQUIRE a.author_id IS UNIQUE",
            "CREATE CONSTRAINT concept_name IF NOT EXISTS FOR (c:Concept) REQUIRE c.name IS UNIQUE",
            "CREATE INDEX finding_session_idx IF NOT EXISTS FOR (f:Finding) ON (f.session_id)",
        ]

        async with drv.session(database=self.database) as session:
            for cypher in constraints:
                try:
                    await session.run(cypher)
                except Exception as exc:
                    logger.warning("Constraint/index statement warning: %s", exc)

        logger.info("Neo4j initialized with spec constraints on database: %s", self.database)

    async def close(self) -> None:
        """Close driver connection pool."""
        if self._driver is not None:
            await self._driver.close()
            self._driver = None

    async def merge_source_node(
        self,
        session_id: str,
        ref_id: str,
        title: str,
        source_id: str | None = None,
        url: str | None = None,
        year: int | None = None,
        source_type: str = "paper",
        citation_count: int | None = None,
    ) -> None:
        """
        Merge a Source node using composite key (session_id, ref_id).
        Idempotent: updating properties on existing node does not create duplicates.
        """
        if not self.enabled or self.driver is None:
            return

        query = """
        MERGE (s:Source {session_id: $session_id, ref_id: $ref_id})
        SET s.source_id = $source_id,
            s.title = $title,
            s.url = $url,
            s.year = $year,
            s.source_type = $source_type,
            s.citation_count = $citation_count
        """
        async with self.driver.session(database=self.database) as session:
            await session.run(
                query,
                session_id=session_id,
                ref_id=ref_id,
                source_id=source_id or f"{session_id}_{ref_id}",
                title=title,
                url=url or "",
                year=year,
                source_type=source_type,
                citation_count=citation_count,
            )

    async def merge_author_and_link(
        self,
        session_id: str,
        ref_id: str,
        author_name: str,
        author_id: str | None = None,
    ) -> None:
        """
        Merge Author by author_id (unique across graph) and link [:AUTHORED] -> Source.
        """
        if not self.enabled or self.driver is None:
            return

        aid = compute_author_id(author_name, author_id)
        query = """
        MERGE (a:Author {author_id: $author_id})
        SET a.name = $author_name
        WITH a
        MATCH (s:Source {session_id: $session_id, ref_id: $ref_id})
        MERGE (a)-[:AUTHORED]->(s)
        """
        async with self.driver.session(database=self.database) as session:
            await session.run(
                query,
                author_id=aid,
                author_name=author_name.strip(),
                session_id=session_id,
                ref_id=ref_id,
            )

    async def merge_concept_node(
        self,
        name: str,
        description: str = "",
    ) -> None:
        """Merge Concept node by unique name."""
        if not self.enabled or self.driver is None:
            return

        query = """
        MERGE (c:Concept {name: $name})
        SET c.description = $description
        """
        async with self.driver.session(database=self.database) as session:
            await session.run(query, name=name.strip(), description=description)

    async def link_source_discusses_concept(
        self,
        session_id: str,
        ref_id: str,
        concept_name: str,
    ) -> None:
        """Create [:DISCUSSES] relationship from Source to Concept."""
        if not self.enabled or self.driver is None:
            return

        query = """
        MATCH (s:Source {session_id: $session_id, ref_id: $ref_id})
        MERGE (c:Concept {name: $concept_name})
        MERGE (s)-[:DISCUSSES]->(c)
        """
        async with self.driver.session(database=self.database) as session:
            await session.run(
                query,
                session_id=session_id,
                ref_id=ref_id,
                concept_name=concept_name.strip(),
            )

    async def merge_finding_node(
        self,
        session_id: str,
        finding_id: str,
        claim: str,
        confidence: float,
    ) -> None:
        """Merge Finding node scoped to session_id."""
        if not self.enabled or self.driver is None:
            return

        query = """
        MERGE (f:Finding {finding_id: $finding_id, session_id: $session_id})
        SET f.claim = $claim,
            f.confidence = $confidence
        """
        async with self.driver.session(database=self.database) as session:
            await session.run(
                query,
                finding_id=finding_id,
                session_id=session_id,
                claim=claim,
                confidence=confidence,
            )

    async def link_finding_to_source(
        self,
        finding_id: str,
        ref_id: str | None = None,
        session_id: str = "",
        source_id: str | None = None,
    ) -> None:
        """Create [:EXTRACTED_FROM] relationship from Finding to Source."""
        if not self.enabled or self.driver is None:
            return

        target_ref_id = ref_id or source_id
        if not target_ref_id:
            raise ValueError("Must provide either ref_id or source_id")

        query = """
        MATCH (f:Finding {finding_id: $finding_id, session_id: $session_id})
        MATCH (s:Source {session_id: $session_id, ref_id: $ref_id})
        MERGE (f)-[:EXTRACTED_FROM]->(s)
        """
        async with self.driver.session(database=self.database) as session:
            await session.run(
                query,
                finding_id=finding_id,
                session_id=session_id,
                ref_id=target_ref_id,
            )

    async def link_finding_relationship(
        self,
        session_id: str,
        source_finding_id: str,
        target_finding_id: str,
        rel_type: str,  # "SUPPORTS" or "CONTRADICTS"
    ) -> None:
        """Create [:SUPPORTS] or [:CONTRADICTS] relationship between two findings."""
        if not self.enabled or self.driver is None:
            return
        if rel_type not in ("SUPPORTS", "CONTRADICTS"):
            raise ValueError(f"Invalid finding relationship type: {rel_type}")

        query = f"""
        MATCH (f1:Finding {{finding_id: $f1, session_id: $session_id}})
        MATCH (f2:Finding {{finding_id: $f2, session_id: $session_id}})
        MERGE (f1)-[:{rel_type}]->(f2)
        """
        async with self.driver.session(database=self.database) as session:
            await session.run(
                query,
                f1=source_finding_id,
                f2=target_finding_id,
                session_id=session_id,
            )

    async def get_session_graph(self, session_id: str) -> dict[str, Any]:
        """
        Retrieve session subgraph for frontend graph visualization.
        Returns `{"enabled": False, "nodes": [], "links": []}` if Neo4j is disabled (spec 02).
        """
        if not self.enabled or self.driver is None:
            return {"enabled": False, "nodes": [], "links": []}

        query = """
        MATCH (n)
        WHERE n.session_id = $session_id OR
              EXISTS { MATCH (n)-[]-(m) WHERE m.session_id = $session_id }
        OPTIONAL MATCH (n)-[r]-(m)
        WHERE m.session_id = $session_id OR n.session_id = $session_id
        RETURN collect(DISTINCT {
            id: elementId(n),
            label: labels(n)[0],
            properties: properties(n)
        }) as nodes,
        collect(DISTINCT {
            source: elementId(startNode(r)),
            target: elementId(endNode(r)),
            type: type(r)
        }) as links
        """
        async with self.driver.session(database=self.database) as session:
            result = await session.run(query, session_id=session_id)
            record = await result.single()
            if record:
                nodes = [n for n in (record["nodes"] or []) if n.get("id") is not None]
                links = [
                    lk
                    for lk in (record["links"] or [])
                    if lk.get("source") is not None
                    and lk.get("target") is not None
                    and lk.get("type") is not None
                ]
                return {
                    "enabled": True,
                    "nodes": nodes,
                    "links": links,
                }

        return {"enabled": True, "nodes": [], "links": []}

    async def get_node_detail(
        self,
        node_id: str,
        session_id: str | None = None,
    ) -> dict[str, Any] | None:
        """
        Retrieve properties and 1-hop neighbors for a single graph node by elementId (UC-09).
        When `session_id` is supplied, both the target node and all returned 1-hop neighbors
        are strictly scoped to that session (shared Author/Concept nodes are allowed only when
        connected to `session_id`, never leaking Source/Finding nodes from other sessions).
        Returns `{"enabled": False}` if Neo4j is disabled, or None if node not found / out of scope.
        """
        if not self.enabled or self.driver is None:
            return {"enabled": False}

        if session_id:
            query = """
            MATCH (n)
            WHERE elementId(n) = $node_id
              AND (
                n.session_id = $session_id
                OR (n.session_id IS NULL AND EXISTS { MATCH (n)-[]-(s) WHERE s.session_id = $session_id })
              )
            OPTIONAL MATCH (n)-[r]-(m)
            WHERE m.session_id = $session_id
               OR (m.session_id IS NULL AND EXISTS { MATCH (m)-[]-(s2) WHERE s2.session_id = $session_id })
            RETURN {
                id: elementId(n),
                label: labels(n)[0],
                properties: properties(n)
            } as node,
            collect(DISTINCT {
                id: elementId(m),
                label: labels(m)[0],
                relationship: type(r),
                properties: properties(m)
            }) as neighbors
            """
            params: dict[str, Any] = {"node_id": node_id, "session_id": session_id}
        else:
            query = """
            MATCH (n)
            WHERE elementId(n) = $node_id
            OPTIONAL MATCH (n)-[r]-(m)
            RETURN {
                id: elementId(n),
                label: labels(n)[0],
                properties: properties(n)
            } as node,
            collect(DISTINCT {
                id: elementId(m),
                label: labels(m)[0],
                relationship: type(r),
                properties: properties(m)
            }) as neighbors
            """
            params = {"node_id": node_id}

        async with self.driver.session(database=self.database) as session:
            result = await session.run(query, **params)
            record = await result.single()
            if not record or not record["node"]:
                return None
            neighbors = [nb for nb in (record["neighbors"] or []) if nb.get("id") is not None]
            return {
                "enabled": True,
                "node": record["node"],
                "neighbors": neighbors,
            }


    # ── Backward Compatibility Helpers (for legacy nodes prior to W4-2) ──

    async def create_paper_node(
        self,
        paper_id: str,
        title: str,
        year: int | None,
        citations: int | None,
        url: str | None,
        session_id: str,
    ) -> None:
        await self.merge_source_node(
            session_id=session_id,
            ref_id=paper_id,
            title=title,
            url=url,
            year=year,
            source_type="paper",
            citation_count=citations,
        )

    async def create_author_and_link(self, author_name: str, paper_id: str, session_id: str = "") -> None:
        await self.merge_author_and_link(
            session_id=session_id,
            ref_id=paper_id,
            author_name=author_name,
        )

    async def create_concept_node(self, name: str, concept_type: str = "") -> None:
        await self.merge_concept_node(name=name, description=concept_type)

    async def create_finding_node(
        self,
        finding_id: str,
        claim: str,
        confidence: float,
        session_id: str,
    ) -> None:
        await self.merge_finding_node(
            session_id=session_id,
            finding_id=finding_id,
            claim=claim,
            confidence=confidence,
        )


# Singleton instance
neo4j_service = Neo4jService()
