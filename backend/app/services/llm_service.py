"""
LLM Service for Mowsis Deep Research Agent (W3-6 + multi-provider Claude support).

All LLM calls throughout the agent MUST pass through this service:
- Supports `google-genai` (Gemini) and `anthropic` (Claude), selected via `LLM_PROVIDER` in `.env`
- Tracks exact input/output token usage from provider metadata
- Enforces `SessionBudget` hard constraints before and after every call
- Provides structured output via Pydantic schema (Gemini response_schema / Claude forced tool_use)
- Retries transient errors (429, 500, 503, 529, timeouts) with exponential backoff (tenacity)
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

import anthropic
from google import genai
from google.genai import types
from google.genai.errors import APIError as GeminiAPIError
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
    """Identify transient network, overload, or rate limit errors eligible for retry."""
    if isinstance(exc, GeminiAPIError):
        return exc.code in (429, 500, 503, 504)
    if isinstance(
        exc,
        (
            anthropic.RateLimitError,
            anthropic.APITimeoutError,
            anthropic.APIConnectionError,
            anthropic.InternalServerError,
        ),
    ):
        return True
    if isinstance(exc, anthropic.APIStatusError) and exc.status_code in (429, 500, 502, 503, 504, 529):
        return True
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError, ConnectionError)):
        return True
    return False


class LLMService:
    """Central gateway for LLM calls with provider switching, budget enforcement, retries, and typing."""

    def __init__(
        self,
        client: genai.Client | None = None,
        model: str | None = None,
        *,
        provider: str | None = None,
        anthropic_client: anthropic.Anthropic | None = None,
    ) -> None:
        self._client = client
        self._anthropic_client = anthropic_client
        # Preserve backward compatibility: explicit Gemini `client` pins provider to "gemini"
        if provider is not None:
            self._provider_override: str | None = provider.strip().lower()
        elif anthropic_client is not None:
            self._provider_override = "claude"
        elif client is not None:
            self._provider_override = "gemini"
        else:
            self._provider_override = None
        self._model_override = model

    @property
    def provider(self) -> str:
        raw = self._provider_override or settings.llm_provider or "gemini"
        normalized = raw.strip().lower()
        if normalized in ("claude", "anthropic"):
            return "claude"
        return "gemini"

    def _resolve_model(self, model: str | None, active_provider: str) -> str:
        if model:
            return model
        if self._model_override:
            return self._model_override
        if active_provider == "claude":
            return settings.claude_model
        return settings.gemini_model

    @property
    def client(self) -> genai.Client:
        if self._client is None:
            self._client = genai.Client(
                api_key=settings.google_api_key,
                http_options=types.HttpOptions(api_version="v1beta"),
            )
        return self._client

    @property
    def anthropic_client(self) -> anthropic.Anthropic:
        if self._anthropic_client is None:
            self._anthropic_client = anthropic.Anthropic(
                api_key=settings.claude_api_key.strip(),
            )
        return self._anthropic_client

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
        """Internal synchronous Gemini generate_content call wrapped with tenacity retry."""
        return self.client.models.generate_content(
            model=model,
            contents=contents,
            config=config,
        )

    @retry(
        retry=retry_if_exception(_is_transient_error),
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=1.5, min=2, max=16),
        reraise=True,
    )
    def _call_anthropic_sync(self, kwargs: dict[str, Any]) -> Any:
        """Internal synchronous Anthropic messages.create call wrapped with tenacity retry."""
        return self.anthropic_client.messages.create(**kwargs)

    @retry(
        retry=retry_if_exception(_is_transient_error),
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=1.5, min=2, max=16),
        reraise=True,
    )
    def _call_anthropic_parse_sync(self, kwargs: dict[str, Any]) -> Any:
        """Internal synchronous Anthropic messages.parse call for native structured outputs."""
        return self.anthropic_client.messages.parse(**kwargs)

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
        Generate raw text/markdown from the configured LLM provider.
        Checks budget before execution and logs token consumption.
        """
        if budget is not None:
            budget.check_hard_limits()

        active_provider = self.provider
        target_model = self._resolve_model(model, active_provider)

        if active_provider == "claude":
            req_kwargs: dict[str, Any] = {
                "model": target_model,
                "max_tokens": max_output_tokens or 8192,
                "messages": [{"role": "user", "content": prompt}],
            }
            if system_instruction:
                req_kwargs["system"] = system_instruction

            resp = await asyncio.to_thread(self._call_anthropic_sync, req_kwargs)
            in_tokens = int(getattr(resp.usage, "input_tokens", 0) or 0)
            out_tokens = int(getattr(resp.usage, "output_tokens", 0) or 0)

            if budget is not None:
                budget.record_tokens(in_tokens, out_tokens)

            text_parts = [
                getattr(block, "text", "")
                for block in (getattr(resp, "content", None) or [])
                if getattr(block, "type", None) == "text"
            ]
            text_content = "\n".join(part for part in text_parts if part).strip()
            return LLMResult(
                data=text_content,
                input_tokens=in_tokens,
                output_tokens=out_tokens,
                total_tokens=in_tokens + out_tokens,
                model=target_model,
            )

        # Gemini path
        config = types.GenerateContentConfig(
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            system_instruction=system_instruction,
        )
        g_resp = await asyncio.to_thread(
            self._call_generate_sync,
            contents=prompt,
            config=config,
            model=target_model,
        )

        in_tokens = 0
        out_tokens = 0
        if g_resp.usage_metadata:
            in_tokens = g_resp.usage_metadata.prompt_token_count or 0
            out_tokens = g_resp.usage_metadata.candidates_token_count or 0

        if budget is not None:
            budget.record_tokens(in_tokens, out_tokens)

        text_content = g_resp.text or ""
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
        Uses Gemini native `response_schema` or Claude forced `tool_use`.
        """
        if budget is not None:
            budget.check_hard_limits()

        active_provider = self.provider
        target_model = self._resolve_model(model, active_provider)

        if active_provider == "claude":
            req_kwargs: dict[str, Any] = {
                "model": target_model,
                "max_tokens": 8192,
                "messages": [{"role": "user", "content": prompt}],
                "output_format": response_schema,
            }
            if system_instruction:
                req_kwargs["system"] = system_instruction

            resp = await asyncio.to_thread(self._call_anthropic_parse_sync, req_kwargs)
            in_tokens = int(getattr(resp.usage, "input_tokens", 0) or 0)
            out_tokens = int(getattr(resp.usage, "output_tokens", 0) or 0)

            if budget is not None:
                budget.record_tokens(in_tokens, out_tokens)

            parsed_data: T
            parsed_out = getattr(resp, "parsed_output", None)
            if parsed_out is not None and isinstance(parsed_out, response_schema):
                parsed_data = parsed_out
            else:
                raw_text = "".join(
                    getattr(block, "text", "")
                    for block in (getattr(resp, "content", None) or [])
                    if getattr(block, "type", None) == "text"
                ).strip()
                if issubclass(response_schema, BaseModel):
                    parsed_data = response_schema.model_validate_json(raw_text or "{}")
                else:
                    parsed_data = json.loads(raw_text or "{}")

            return LLMResult(
                data=parsed_data,
                input_tokens=in_tokens,
                output_tokens=out_tokens,
                total_tokens=in_tokens + out_tokens,
                model=target_model,
            )

        # Gemini path
        config = types.GenerateContentConfig(
            temperature=temperature,
            response_mime_type="application/json",
            response_schema=response_schema,
            system_instruction=system_instruction,
        )

        g_resp = await asyncio.to_thread(
            self._call_generate_sync,
            contents=prompt,
            config=config,
            model=target_model,
        )

        in_tokens = 0
        out_tokens = 0
        if g_resp.usage_metadata:
            in_tokens = g_resp.usage_metadata.prompt_token_count or 0
            out_tokens = g_resp.usage_metadata.candidates_token_count or 0

        if budget is not None:
            budget.record_tokens(in_tokens, out_tokens)

        if hasattr(g_resp, "parsed") and isinstance(g_resp.parsed, response_schema):
            parsed_data = g_resp.parsed
        else:
            text = g_resp.text or "{}"
            if issubclass(response_schema, BaseModel):
                parsed_data = response_schema.model_validate_json(text)
            else:
                parsed_data = json.loads(text)

        return LLMResult(
            data=parsed_data,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            total_tokens=in_tokens + out_tokens,
            model=target_model,
        )


def get_judge_llm_service() -> LLMService:
    """
    Build an independent LLM-as-a-Judge service for Week 6 evaluation (W6-2).
    Uses Claude (`CLAUDE_JUDGE_MODEL`) when `CLAUDE_API_KEY` is configured so the judge
    comes from an independent model family relative to Gemini.
    """
    if settings.claude_api_key.strip():
        return LLMService(provider="claude", model=settings.claude_judge_model)
    return LLMService(provider="gemini", model=settings.gemini_model)


# Singleton instance (follows settings.llm_provider dynamically)
llm_service = LLMService()
