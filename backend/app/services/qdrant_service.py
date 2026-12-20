"""
Qdrant Vector Database Service for Mowsis Deep Research Agent (W3-5).

Handles document ingestion (chunk -> embed -> store) and semantic search:
- Cosine distance, 768 dimensions (Gemini embedding)
- Creates payload index on `session_id` and `source_id`
- Payload structure (spec 02): `session_id, source_id, source_type, chunk_id, text, title, url`
- Always filters queries strictly by `session_id`
- Uses modern `query_points` API (compatible with qdrant-client >= 1.12)
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    VectorParams,
)

from app.config import settings
from app.services.chunking import chunk_document_structured
from app.services.embedding_service import embedding_service

logger = logging.getLogger(__name__)


class QdrantService:
    """Manages vector storage and similarity search in Qdrant with session isolation."""

    def __init__(self, client: AsyncQdrantClient | None = None) -> None:
        self._client: AsyncQdrantClient | None = client
        self.collection_name = settings.qdrant_collection
        self.vector_size = settings.embedding_dim  # 768

    @property
    def client(self) -> AsyncQdrantClient:
        """Provide or lazily initialize the AsyncQdrantClient."""
        if self._client is None:
            self._client = AsyncQdrantClient(url=settings.qdrant_url)
        return self._client

    async def initialize(self) -> None:
        """Initialize collection with 768 dims, Cosine distance, and payload indexes."""
        collections = await self.client.get_collections()
        existing_names = [c.name for c in collections.collections]

        if self.collection_name not in existing_names:
            await self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(
                    size=self.vector_size,
                    distance=Distance.COSINE,
                ),
            )
            # Create payload indexes for fast filtering
            await self.client.create_payload_index(
                collection_name=self.collection_name,
                field_name="session_id",
                field_schema=PayloadSchemaType.KEYWORD,
            )
            await self.client.create_payload_index(
                collection_name=self.collection_name,
                field_name="source_id",
                field_schema=PayloadSchemaType.KEYWORD,
            )
            logger.info("Created Qdrant collection: %s (dim=%d)", self.collection_name, self.vector_size)
        else:
            logger.info("Qdrant collection exists: %s", self.collection_name)

    async def close(self) -> None:
        """Close client connection pool."""
        if self._client is not None:
            await self._client.close()
            self._client = None

    async def ingest_document(
        self,
        session_id: str,
        source_id: str,
        content: str,
        source_type: str = "webpage",
        title: str = "",
        url: str | None = None,
        metadata: dict[str, Any] | None = None,
        chunk_size: int = 2400,
        chunk_overlap: int = 200,
        max_chunks: int | None = None,
        year: int | None = None,
    ) -> int:
        """
        Chunk document text with structure/table awareness, compute 768-dim embeddings,
        and upsert points into Qdrant.
        Stores payload according to spec 02 plus v1.1 structural fields:
            session_id, source_id, source_type, chunk_id, text, title, url,
            section_path, section_priority, has_table, original_index
        Returns count of ingested chunks.
        """
        effective_max_chunks = max_chunks if max_chunks is not None else 6
        structured_chunks = chunk_document_structured(
            content,
            title=title,
            year=year,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            max_chunks=effective_max_chunks,
        )
        if not structured_chunks:
            logger.warning("No chunks generated for source: %s", source_id)
            return 0

        chunk_texts = [sc.text for sc in structured_chunks]
        embeddings = await embedding_service.embed_texts(chunk_texts, task_type="RETRIEVAL_DOCUMENT")

        points: list[PointStruct] = []
        extra_meta = metadata or {}

        for i, (sc, embedding) in enumerate(zip(structured_chunks, embeddings, strict=True)):
            point_id = str(uuid.uuid4())
            chunk_id = f"{source_id}_chunk_{i}"
            payload: dict[str, Any] = {
                "session_id": session_id,
                "source_id": source_id,
                "source_type": source_type,
                "chunk_id": chunk_id,
                "chunk_index": i,
                "original_index": sc.original_index,
                "section_path": sc.section_path,
                "section_priority": sc.priority,
                "has_table": sc.has_table,
                "text": sc.text,
                "content": sc.text,  # alias for backwards compatibility
                "title": title,
                "url": url or "",
                **extra_meta,
            }
            points.append(
                PointStruct(
                    id=point_id,
                    vector=embedding,
                    payload=payload,
                )
            )

        await self.client.upsert(
            collection_name=self.collection_name,
            points=points,
        )
        logger.info("Ingested %d chunk(s) for %s in session %s", len(points), source_id, session_id)
        return len(points)

    async def search(
        self,
        session_id: str,
        query_text: str,
        top_k: int = 5,
    ) -> list[dict[str, Any]]:
        """
        Semantic similarity search strictly filtered by session_id.
        Uses modern `query_points` API.
        """
        query_vector = await embedding_service.embed_single(query_text, task_type="RETRIEVAL_QUERY")

        response = await self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=Filter(
                must=[
                    FieldCondition(
                        key="session_id",
                        match=MatchValue(value=session_id),
                    )
                ]
            ),
            limit=top_k,
            with_payload=True,
        )

        results: list[dict[str, Any]] = []
        for point in response.points:
            payload = point.payload or {}
            results.append({
                "id": str(point.id),
                "score": point.score,
                "source_id": payload.get("source_id", ""),
                "source_type": payload.get("source_type", ""),
                "chunk_id": payload.get("chunk_id", ""),
                "title": payload.get("title", ""),
                "url": payload.get("url", ""),
                "text": payload.get("text", payload.get("content", "")),
                "content": payload.get("content", payload.get("text", "")),
                **{k: v for k, v in payload.items() if k not in ("text", "content")},
            })

        return results

    def _chunk_text(
        self, text: str, chunk_size: int, overlap: int
    ) -> list[str]:
        """Deprecated character-based chunking fallback kept for backwards compatibility."""
        if not text:
            return []

        chunks: list[str] = []
        start = 0
        text_len = len(text)
        while start < text_len:
            end = start + chunk_size
            chunk = text[start:end]
            cleaned = chunk.strip()
            if cleaned:
                chunks.append(cleaned)
            start += max(1, chunk_size - overlap)

        return chunks


# Singleton instance
qdrant_service = QdrantService()
