"""
Embedding Service for Mowsis Deep Research Agent (W3-5).

Generates vector embeddings using Google Gemini Embedding (768 dimensions):
- Abstracted over `google-genai` SDK 1.0+
- Enforces `output_dimensionality=settings.embedding_dim` (768)
- Splits large inputs into batches (<= 100 items per request)
- Retries transient errors with exponential backoff (tenacity)
- Differentiates RETRIEVAL_DOCUMENT and RETRIEVAL_QUERY task types
"""

from __future__ import annotations

import asyncio
import logging

from google import genai
from google.genai import types
from google.genai.errors import APIError
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from app.config import settings

logger = logging.getLogger(__name__)

_MAX_BATCH_SIZE = 100


def _is_transient_error(exc: BaseException) -> bool:
    if isinstance(exc, APIError):
        return exc.code in (429, 500, 503, 504)
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError, ConnectionError)):
        return True
    return False


class EmbeddingService:
    """Generates 768-dimensional embeddings using Gemini embedding models."""

    def __init__(
        self,
        client: genai.Client | None = None,
        model: str | None = None,
        dimension: int | None = None,
    ) -> None:
        self._client = client
        self._model = model or settings.embedding_model
        self._dimension = dimension or settings.embedding_dim

    @property
    def client(self) -> genai.Client:
        if self._client is None:
            self._client = genai.Client(
                api_key=settings.google_api_key,
                http_options=types.HttpOptions(api_version="v1beta"),
            )
        return self._client

    @retry(
        retry=retry_if_exception(_is_transient_error),
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=1.5, min=2, max=16),
        reraise=True,
    )
    def _call_embed_sync(
        self,
        contents: list[str] | str,
        task_type: str,
    ) -> types.EmbedContentResponse:
        """Call embed_content with retry on transient failures."""
        config = types.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=self._dimension,
        )
        return self.client.models.embed_content(
            model=self._model,
            contents=contents,
            config=config,
        )

    async def embed_texts(
        self,
        texts: list[str],
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> list[list[float]]:
        """
        Generate embeddings for a list of document chunks.
        Splits into batches of up to 100 texts to respect API limits.
        """
        if not texts:
            return []

        all_vectors: list[list[float]] = []

        for i in range(0, len(texts), _MAX_BATCH_SIZE):
            batch = texts[i : i + _MAX_BATCH_SIZE]
            resp = await asyncio.to_thread(self._call_embed_sync, batch, task_type)
            if not resp.embeddings:
                raise RuntimeError(f"Embedding API returned no embeddings for batch of size {len(batch)}")

            for emb in resp.embeddings:
                values = emb.values or []
                if len(values) != self._dimension:
                    raise ValueError(
                        f"Expected embedding dimensionality {self._dimension}, got {len(values)}"
                    )
                all_vectors.append(values)

        return all_vectors

    async def embed_single(
        self,
        text: str,
        task_type: str = "RETRIEVAL_QUERY",
    ) -> list[float]:
        """Generate embedding vector for a single search query string."""
        if not text.strip():
            raise ValueError("Cannot embed an empty query text")

        resp = await asyncio.to_thread(self._call_embed_sync, text, task_type)
        if not resp.embeddings or not resp.embeddings[0].values:
            raise RuntimeError(f"Embedding API returned empty vector for query: {text[:50]!r}")

        values = resp.embeddings[0].values
        if len(values) != self._dimension:
            raise ValueError(
                f"Expected embedding dimensionality {self._dimension}, got {len(values)}"
            )
        return values


# Singleton instance
embedding_service = EmbeddingService()
