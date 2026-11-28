"""
Integration tests for EmbeddingService, QdrantService, and Neo4jService with live DBs (W3-5).
Run manually: pytest -m integration
"""

from __future__ import annotations

import uuid

import pytest

from app.services.embedding_service import embedding_service
from app.services.neo4j_service import neo4j_service
from app.services.qdrant_service import qdrant_service


@pytest.mark.integration
async def test_live_gemini_embedding() -> None:
    vector = await embedding_service.embed_single("Direct Preference Optimization vs PPO")
    assert len(vector) == 768
    assert all(isinstance(v, float) for v in vector)


@pytest.mark.integration
async def test_live_qdrant_ingest_and_session_isolation() -> None:
    test_session_id = f"test_session_{uuid.uuid4().hex[:8]}"
    other_session_id = f"other_session_{uuid.uuid4().hex[:8]}"

    await qdrant_service.initialize()

    # Ingest document for test_session_id
    chunks_count = await qdrant_service.ingest_document(
        session_id=test_session_id,
        source_id="REF_TEST",
        content="Direct Preference Optimization (DPO) optimizes language models directly from human preferences without reinforcement learning.",
        source_type="paper",
        title="DPO Paper",
        url="https://arxiv.org/abs/2305.18290",
    )
    assert chunks_count > 0

    # Search within test_session_id -> must find it
    hits = await qdrant_service.search(
        session_id=test_session_id,
        query_text="human preference optimization",
        top_k=3,
    )
    assert len(hits) > 0
    assert hits[0]["source_id"] == "REF_TEST"

    # Search with other_session_id -> must return 0 results (session isolation enforced)
    isolated_hits = await qdrant_service.search(
        session_id=other_session_id,
        query_text="human preference optimization",
        top_k=3,
    )
    assert len(isolated_hits) == 0


@pytest.mark.integration
async def test_live_neo4j_idempotent_merge() -> None:
    if not neo4j_service.enabled or neo4j_service.driver is None:
        pytest.skip("Neo4j is disabled")

    test_session_id = f"sess_{uuid.uuid4().hex[:8]}"
    ref_id = "REF_1"

    await neo4j_service.initialize()

    # Merge source twice (idempotence check)
    await neo4j_service.merge_source_node(
        session_id=test_session_id,
        ref_id=ref_id,
        title="Attention Is All You Need",
        year=2017,
        source_type="paper",
    )
    await neo4j_service.merge_source_node(
        session_id=test_session_id,
        ref_id=ref_id,
        title="Attention Is All You Need",
        year=2017,
        source_type="paper",
    )

    # Merge author and concept
    await neo4j_service.merge_author_and_link(
        session_id=test_session_id,
        ref_id=ref_id,
        author_name="Ashish Vaswani",
        author_id="1741101",
    )
    await neo4j_service.link_source_discusses_concept(
        session_id=test_session_id,
        ref_id=ref_id,
        concept_name="Transformer Architecture",
    )

    # Fetch subgraph
    graph = await neo4j_service.get_session_graph(test_session_id)
    assert graph["enabled"] is True
    assert len(graph["nodes"]) >= 2
    assert len(graph["links"]) >= 2

    # Verify duplicate write didn't duplicate Source node
    source_nodes = [
        n for n in graph["nodes"]
        if n.get("label") == "Source" and n.get("properties", {}).get("ref_id") == "REF_1"
    ]
    assert len(source_nodes) == 1
