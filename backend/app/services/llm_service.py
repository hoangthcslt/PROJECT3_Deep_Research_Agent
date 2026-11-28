"""
LLM Service for Mowsis Deep Research Agent (W3-6).

All LLM calls throughout the agent MUST pass through this service:
- Abstracted over `google-genai` (SDK 1.0+)
- Tracks token usage (`usage_metadata.prompt_token_count`, `candidates_token_count`)
- Enforces `SessionBudget` hard constraints before and after every call
- Provides structured output via Pydantic response_schema
- Retries transient errors with exponential backoff (tenacity)
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from google import genai
from google.genai import types
from google.genai.errors import APIError
from pydantic import BaseModel
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from app.config import settings
from app.models.budget import SessionBudget

logger = logging.getLogger(__name__)

T = TypeVar("T")


@dataclass
class LLMResult(Generic[T]):
    """Result envelope containing typed response data and token audit metadata."""

    data: T
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    model: str = "gemini-2.5-flash"


def _is_transient_error(exc: BaseException) -> bool:
    """Identify transient network or rate limit errors eligible for retry."""
    if isinstance(exc, APIError):
        # 429 Resource Exhausted / Rate Limit, 500/503 Server Errors
        return exc.code in (429, 500, 503, 504)
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError, ConnectionError)):
        return True
    return False


class LLMService:
    """Central gateway for LLM calls with budget enforcement, retries, and typing."""

    def __init__(self, client: genai.Client | None = None, model: str | None = None) -> None:
        self._client = client
        self._model = model or settings.gemini_model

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
    def _call_generate_sync(
        self,
        contents: str | list[Any],
        config: types.GenerateContentConfig,
        model: str,
    ) -> types.GenerateContentResponse:
        """Internal synchronous generate_content call wrapped with tenacity retry."""
        return self.client.models.generate_content(
            model=model,
            contents=contents,
            config=config,
        )

    async def generate_text(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.2,
        max_output_tokens: int | None = None,
        budget: SessionBudget | None = None,
        model: str | None = None,
    ) -> LLMResult[str]:
        """
        Generate raw text/markdown from Gemini LLM.
        Checks budget before execution and logs token consumption.
        """
        if budget is not None:
            budget.check_hard_limits()

        target_model = model or self._model
        config = types.GenerateContentConfig(
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            system_instruction=system_instruction,
        )

        resp = await asyncio.to_thread(
            self._call_generate_sync,
            contents=prompt,
            config=config,
            model=target_model,
        )

        in_tokens = 0
        out_tokens = 0
        if resp.usage_metadata:
            in_tokens = resp.usage_metadata.prompt_token_count or 0
            out_tokens = resp.usage_metadata.candidates_token_count or 0

        if budget is not None:
            budget.record_tokens(in_tokens, out_tokens)

        text_content = resp.text or ""
        return LLMResult(
            data=text_content,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            total_tokens=in_tokens + out_tokens,
            model=target_model,
        )

    async def generate_structured(
        self,
        prompt: str,
        response_schema: type[T],
        system_instruction: str | None = None,
        temperature: float = 0.0,
        budget: SessionBudget | None = None,
        model: str | None = None,
    ) -> LLMResult[T]:
        """
        Generate structured output adhering to a Pydantic schema.
        Extracts typed object from response and enforces token budget.
        """
        if budget is not None:
            budget.check_hard_limits()

        target_model = model or self._model
        config = types.GenerateContentConfig(
            temperature=temperature,
            response_mime_type="application/json",
            response_schema=response_schema,
            system_instruction=system_instruction,
        )

        resp = await asyncio.to_thread(
            self._call_generate_sync,
            contents=prompt,
            config=config,
            model=target_model,
        )

        in_tokens = 0
        out_tokens = 0
        if resp.usage_metadata:
            in_tokens = resp.usage_metadata.prompt_token_count or 0
            out_tokens = resp.usage_metadata.candidates_token_count or 0

        if budget is not None:
            budget.record_tokens(in_tokens, out_tokens)

        # Parse output into requested Pydantic schema
        parsed_data: T
        if hasattr(resp, "parsed") and isinstance(resp.parsed, response_schema):
            parsed_data = resp.parsed
        else:
            # Fallback if SDK parsed field not directly matching
            text = resp.text or "{}"
            if issubclass(response_schema, BaseModel):
                parsed_data = response_schema.model_validate_json(text)
            else:
                import json

                parsed_data = json.loads(text)

        return LLMResult(
            data=parsed_data,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            total_tokens=in_tokens + out_tokens,
            model=target_model,
        )


# Singleton instance
llm_service = LLMService()
