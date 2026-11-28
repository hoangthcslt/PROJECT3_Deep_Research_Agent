"""
Unit tests for EmbeddingService, QdrantService, and Neo4jService (W3-5).
All external network / database clients are faked (unit test suite).
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from qdrant_client.models import ScoredPoint

from app.services.embedding_service import EmbeddingService
from app.services.neo4j_service import Neo4jService, compute_author_id
from app.services.qdrant_service import QdrantService

# ── EmbeddingService Unit Tests ──


def test_embedding_service_requires_non_empty_query() -> None:
    service = EmbeddingService(client=SimpleNamespace())
    with pytest.raises(ValueError, match="empty query text"):
        import asyncio
        asyncio.run(service.embed_single("   "))


async def test_embedding_service_batch_splitting() -> None:
    batches_received: list[list[str]] = []

    class _FakeModels:
        def embed_content(self, *, model: str, contents: Any, config: Any) -> Any:
            assert config.output_dimensionality == 768
            batches_received.append(contents)
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=[0.1] * 768) for _ in contents]
            )

    fake_client = SimpleNamespace(models=_FakeModels())
    service = EmbeddingService(client=fake_client, dimension=768)

    # 150 texts should be split into 2 batches (100 + 50)
    input_texts = [f"Text chunk {i}" for i in range(150)]
    results = await service.embed_texts(input_texts)

    assert len(results) == 150
    assert len(batches_received) == 2
    assert len(batches_received[0]) == 100
    assert len(batches_received[1]) == 50


# ── QdrantService Unit Tests ──


async def test_qdrant_ingest_and_search_with_fakes(monkeypatch: pytest.MonkeyPatch) -> None:
    upserted_points: list[Any] = []

    class _FakeQdrantClient:
        async def upsert(self, collection_name: str, points: list[Any]) -> None:
            upserted_points.extend(points)

        async def query_points(self, collection_name: str, **kwargs: Any) -> Any:
            # Verify session_id filter is strictly applied
            q_filter = kwargs.get("query_filter")
            assert q_filter is not None
            assert len(q_filter.must) == 1
            assert q_filter.must[0].key == "session_id"
            assert q_filter.must[0].match.value == "sess_test_123"

            point = ScoredPoint(
                id=1,
                version=1,
                score=0.92,
                payload={
                    "session_id": "sess_test_123",
                    "source_id": "REF_1",
                    "source_type": "paper",
                    "chunk_id": "REF_1_chunk_0",
                    "text": "Multi-Head Attention mechanism.",
                    "title": "Attention Paper",
                    "url": "https://arxiv.org/abs/1706.03762",
                },
                vector=None,
            )
            return SimpleNamespace(points=[point])

    fake_client = _FakeQdrantClient()
    service = QdrantService(client=fake_client)  # type: ignore

    # Mock embedding_service to return deterministic 768-dim vectors
    class _FakeEmbeddingService:
        async def embed_texts(self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
            return [[0.1] * 768 for _ in texts]

        async def embed_single(self, text: str, task_type: str = "RETRIEVAL_QUERY") -> list[float]:
            return [0.1] * 768

    import importlib
    qm = importlib.import_module("app.services.qdrant_service")
    monkeypatch.setattr(qm, "embedding_service", _FakeEmbeddingService())

    # Ingest document
    count = await service.ingest_document(
        session_id="sess_test_123",
        source_id="REF_1",
        content="Transformer networks use multi-head self-attention mechanisms to compute representations.",
        source_type="paper",
        title="Attention Paper",
        url="https://arxiv.org/abs/1706.03762",
    )
    assert count > 0
    assert len(upserted_points) == count
    payload = upserted_points[0].payload
    assert payload["session_id"] == "sess_test_123"
    assert payload["source_id"] == "REF_1"
    assert "chunk_id" in payload
    assert "text" in payload

    # Search with session isolation
    hits = await service.search(session_id="sess_test_123", query_text="attention mechanism", top_k=3)
    assert len(hits) == 1
    assert hits[0]["source_id"] == "REF_1"
    assert hits[0]["score"] == 0.92
    assert "Multi-Head Attention" in hits[0]["text"]


# ── Neo4jService Unit Tests ──


def test_compute_author_id() -> None:
    # Explicit author_id preserved
    assert compute_author_id("Ashish Vaswani", author_id="1741101") == "1741101"

    # Missing author_id produces deterministic normalized hash
    id1 = compute_author_id("Ashish Vaswani")
    id2 = compute_author_id("  ashish   vaswani  ")
    assert id1 == id2
    assert id1.startswith("auth_")


async def test_neo4j_service_disabled_skips_cleanly() -> None:
    service = Neo4jService()
    service.enabled = False

    # All calls must return immediately without error when disabled
    await service.initialize()
    await service.merge_source_node("s1", "REF_1", "Title")
    await service.merge_author_and_link("s1", "REF_1", "Author")
    await service.merge_concept_node("Transformer")
    await service.merge_finding_node("s1", "f1", "Claim", 0.9)
    await service.link_finding_to_source("s1", "f1", "REF_1")

    res = await service.get_session_graph("s1")
    assert res["enabled"] is False
    assert res["nodes"] == []
    assert res["links"] == []
