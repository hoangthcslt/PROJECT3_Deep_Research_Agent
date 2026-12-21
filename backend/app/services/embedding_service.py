"""
Embedding Service for Mowsis Deep Research Agent (W3-5).

Generates vector embeddings using Google Gemini Embedding (768 dimensions):
- Abstracted over `google-genai` SDK 1.0+
- Enforces `output_dimensionality=settings.embedding_dim` (768)
- Splits large inputs into batches (<= 100 items per request)
- Retries transient errors with exponential backoff (tenacity)
- Differentiates RETRIEVAL_DOCUMENT and RETRIEVAL_QUERY task types
- Optional OpenAI embeddings (`EMBEDDING_PROVIDER=openai`, `dimensions=EMBEDDING_DIM`) so the
  Qdrant 768-d collection stays compatible
"""

from __future__ import annotations

import asyncio
import logging

import openai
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
from app.tools.cache import get_cached_embeddings, set_cached_embeddings

logger = logging.getLogger(__name__)

_MAX_BATCH_SIZE = 100


def _is_transient_error(exc: BaseException) -> bool:
    if isinstance(exc, APIError):
        return exc.code in (429, 500, 503, 504)
    if isinstance(exc, openai.RateLimitError):
        return getattr(exc, "code", None) != "insufficient_quota"
    if isinstance(exc, (openai.APITimeoutError, openai.APIConnectionError, openai.InternalServerError)):
        return True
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
        use_cache: bool | None = None,
    ) -> None:
        self._client = client
        # An injected Gemini client pins the provider (tests / custom callers)
        self._provider = "gemini" if client is not None else settings.embedding_provider.strip().lower()
        self._openai_client: openai.OpenAI | None = None
        default_model = settings.openai_embedding_model if self._provider == "openai" else settings.embedding_model
        self._model = model or default_model
        self._dimension = dimension or settings.embedding_dim
        # Default to SQLite caching for real API calls; bypass when mock client is injected unless opted in
        self._use_cache = (client is None) if use_cache is None else use_cache

    @property
    def client(self) -> genai.Client:
        if self._client is None:
            self._client = genai.Client(
                api_key=settings.google_api_key,
                http_options=types.HttpOptions(api_version="v1beta"),
            )
        return self._client

    @property
    def openai_client(self) -> openai.OpenAI:
        if self._openai_client is None:
            self._openai_client = openai.OpenAI(
                api_key=settings.openai_api_key.strip(),
                base_url=settings.openai_base_url.strip() or None,
                timeout=60.0,
                max_retries=0,
            )
        return self._openai_client

    @retry(
        retry=retry_if_exception(_is_transient_error),
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=2.0, min=3, max=35),
        reraise=True,
    )
    def _call_openai_embed_sync(self, contents: list[str]) -> list[list[float]]:
        resp = self.openai_client.embeddings.create(
            model=self._model,
            input=contents,
            dimensions=self._dimension,
        )
        return [list(item.embedding) for item in sorted(resp.data, key=lambda d: d.index)]

    def _embed_batch_sync(self, contents: list[str], task_type: str) -> list[list[float]]:
        """Embed a batch with the configured provider and validate dimensionality."""
        if self._provider == "openai":
            vectors = self._call_openai_embed_sync(contents)
        else:
            resp = self._call_embed_sync(contents, task_type)
            if not resp.embeddings:
                raise RuntimeError(f"Embedding API returned no embeddings for batch of size {len(contents)}")
            vectors = [list(emb.values or []) for emb in resp.embeddings]
        for values in vectors:
            if len(values) != self._dimension:
                raise ValueError(f"Expected embedding dimensionality {self._dimension}, got {len(values)}")
        return vectors

    @retry(
        retry=retry_if_exception(_is_transient_error),
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=2.0, min=3, max=35),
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
        Uses content-addressed SQLite cache to avoid redundant API calls on repeated runs,
        and splits uncached inputs into batches of up to 100 texts.
        """
        if not texts:
            return []

        cached_map: dict[int, list[float]] = (
            get_cached_embeddings(self._model, self._dimension, task_type, texts)
            if self._use_cache
            else {}
        )
        missing_indices = [idx for idx in range(len(texts)) if idx not in cached_map]
        if cached_map:
            logger.debug(
                "Embedding cache hit %d/%d chunk(s) for task_type=%s",
                len(cached_map),
                len(texts),
                task_type,
            )

        if missing_indices:
            missing_texts = [texts[idx] for idx in missing_indices]
            computed_vectors: list[list[float]] = []

            for i in range(0, len(missing_texts), _MAX_BATCH_SIZE):
                batch = missing_texts[i : i + _MAX_BATCH_SIZE]
                computed_vectors.extend(await asyncio.to_thread(self._embed_batch_sync, batch, task_type))

                # Gentle pacing on live API calls to respect Free Tier 30k embed TPM limit
                if self._client is not None and self._use_cache and len(batch) >= 4:
                    await asyncio.sleep(1.5)

            if self._use_cache:
                set_cached_embeddings(
                    self._model,
                    self._dimension,
                    task_type,
                    missing_texts,
                    computed_vectors,
                )

            for idx, vec in zip(missing_indices, computed_vectors, strict=True):
                cached_map[idx] = vec

        return [cached_map[idx] for idx in range(len(texts))]

    async def embed_single(
        self,
        text: str,
        task_type: str = "RETRIEVAL_QUERY",
    ) -> list[float]:
        """Generate embedding vector for a single search query string (with SQLite cache)."""
        if not text.strip():
            raise ValueError("Cannot embed an empty query text")

        if self._use_cache:
            cached = get_cached_embeddings(self._model, self._dimension, task_type, [text])
            if 0 in cached:
                return cached[0]

        vectors = await asyncio.to_thread(self._embed_batch_sync, [text], task_type)
        if not vectors or not vectors[0]:
            raise RuntimeError(f"Embedding API returned empty vector for query: {text[:50]!r}")

        values = vectors[0]
        if self._use_cache:
            set_cached_embeddings(self._model, self._dimension, task_type, [text], [values])
        return values


# Singleton instance
embedding_service = EmbeddingService()
