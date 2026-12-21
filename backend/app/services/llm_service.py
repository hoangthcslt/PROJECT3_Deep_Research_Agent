"""
LLM Service for Mowsis Deep Research Agent (W3-6 + multi-provider Claude support).

All LLM calls throughout the agent MUST pass through this service:
- Supports `google-genai` (Gemini), `anthropic` (Claude) and `openai` (OpenAI / compatible endpoints),
  selected via `LLM_PROVIDER` in `.env`
- Tracks exact input/output token usage from provider metadata
- Enforces `SessionBudget` hard constraints before and after every call
- Provides structured output via Pydantic schema (Gemini response_schema / Claude structured output /
  OpenAI strict json_schema with JSON-mode fallback)
- Retries transient errors (429, 500, 503, 529, timeouts) with exponential backoff (tenacity)
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

import anthropic
import openai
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

# Optional OpenAI request params that some models reject (dropped + remembered per model on 400).
_OPENAI_OPTIONAL_PARAMS = ("temperature", "reasoning_effort")
_OPENAI_UNSUPPORTED_PARAMS: dict[str, set[str]] = {}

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
    if isinstance(exc, openai.RateLimitError):
        # `insufficient_quota` is a billing problem, not a transient spike: fail fast instead of retrying.
        return getattr(exc, "code", None) != "insufficient_quota"
    if isinstance(exc, (openai.APITimeoutError, openai.APIConnectionError, openai.InternalServerError)):
        return True
    if isinstance(exc, openai.APIStatusError) and exc.status_code in (500, 502, 503, 504):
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
        openai_client: openai.OpenAI | None = None,
    ) -> None:
        self._client = client
        self._anthropic_client = anthropic_client
        self._openai_client = openai_client
        # Preserve backward compatibility: explicit Gemini `client` pins provider to "gemini"
        if provider is not None:
            self._provider_override: str | None = provider.strip().lower()
        elif anthropic_client is not None:
            self._provider_override = "claude"
        elif openai_client is not None:
            self._provider_override = "openai"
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
        if normalized == "openai":
            return "openai"
        return "gemini"

    def _resolve_model(self, model: str | None, active_provider: str) -> str:
        if model:
            return model
        if self._model_override:
            return self._model_override
        if active_provider == "claude":
            return settings.claude_model
        if active_provider == "openai":
            return settings.openai_model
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

    @property
    def openai_client(self) -> openai.OpenAI:
        if self._openai_client is None:
            self._openai_client = openai.OpenAI(
                api_key=settings.openai_api_key.strip(),
                base_url=settings.openai_base_url.strip() or None,
                timeout=120.0,
                max_retries=0,  # retries are handled by tenacity below
            )
        return self._openai_client

    @staticmethod
    def _is_openai_reasoning_model(model: str) -> bool:
        """gpt-5* / o-series reject a custom `temperature` and accept `reasoning_effort` instead."""
        name = model.lower().rsplit("/", 1)[-1]
        return name.startswith(("gpt-5", "gpt-6", "o1", "o3", "o4"))

    def _openai_request(
        self,
        model: str,
        prompt: str,
        system_instruction: str | None,
        temperature: float,
        max_output_tokens: int | None = None,
    ) -> dict[str, Any]:
        messages: list[dict[str, str]] = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt})
        req: dict[str, Any] = {"model": model, "messages": messages}
        unsupported = _OPENAI_UNSUPPORTED_PARAMS.get(model, set())
        if self._is_openai_reasoning_model(model):
            if settings.openai_reasoning_effort.strip() and "reasoning_effort" not in unsupported:
                req["reasoning_effort"] = settings.openai_reasoning_effort.strip()
        elif "temperature" not in unsupported:
            req["temperature"] = temperature
        if max_output_tokens:
            req["max_completion_tokens"] = max_output_tokens
        return req

    @retry(
        retry=retry_if_exception(_is_transient_error),
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=1.5, min=2, max=16),
        reraise=True,
    )
    def _call_openai_sync(self, kwargs: dict[str, Any]) -> Any:
        """Internal synchronous OpenAI chat.completions.create call."""
        return self.openai_client.chat.completions.create(**kwargs)

    @retry(
        retry=retry_if_exception(_is_transient_error),
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=1.5, min=2, max=16),
        reraise=True,
    )
    def _call_openai_parse_sync(self, kwargs: dict[str, Any]) -> Any:
        """Internal synchronous OpenAI chat.completions.parse call (strict json_schema)."""
        return self.openai_client.chat.completions.parse(**kwargs)

    @staticmethod
    def _openai_usage(resp: Any) -> tuple[int, int]:
        usage = getattr(resp, "usage", None)
        return (
            int(getattr(usage, "prompt_tokens", 0) or 0),
            int(getattr(usage, "completion_tokens", 0) or 0),
        )

    async def _openai_call(self, fn: Any, kwargs: dict[str, Any]) -> Any:
        """
        Call OpenAI; if the model rejects an optional sampling parameter (e.g. a reasoning model
        refusing `temperature`), drop it, remember that for the model, and retry once.
        """
        try:
            return await asyncio.to_thread(fn, kwargs)
        except openai.BadRequestError as exc:
            message = str(exc)
            dropped = [p for p in _OPENAI_OPTIONAL_PARAMS if p in kwargs and f"'{p}'" in message]
            if not dropped:
                raise
            model = str(kwargs.get("model", ""))
            _OPENAI_UNSUPPORTED_PARAMS.setdefault(model, set()).update(dropped)
            logger.info("OpenAI model %s does not support %s; retrying without it", model, dropped)
            return await asyncio.to_thread(fn, {k: v for k, v in kwargs.items() if k not in dropped})

    async def _openai_structured(
        self,
        prompt: str,
        response_schema: type[T],
        system_instruction: str | None,
        temperature: float,
        target_model: str,
    ) -> tuple[T, int, int]:
        """Strict json_schema first; if the endpoint rejects the schema, fall back to JSON mode + Pydantic."""
        req = self._openai_request(target_model, prompt, system_instruction, temperature)
        try:
            resp = await self._openai_call(
                self._call_openai_parse_sync, {**req, "response_format": response_schema}
            )
            in_tok, out_tok = self._openai_usage(resp)
            message = resp.choices[0].message
            if getattr(message, "refusal", None):
                raise RuntimeError(f"OpenAI refused the request: {message.refusal}")
            if message.parsed is not None:
                return message.parsed, in_tok, out_tok
            raw = message.content or "{}"
        except openai.BadRequestError as exc:
            logger.warning("OpenAI strict schema rejected for %s (%s); retrying in JSON mode", response_schema, exc)
            schema_json = (
                json.dumps(response_schema.model_json_schema(), ensure_ascii=False)
                if issubclass(response_schema, BaseModel)
                else "{}"
            )
            json_system = (
                (system_instruction + "\n\n" if system_instruction else "")
                + "Respond with a single JSON object that validates against this JSON Schema:\n"
                + schema_json
            )
            json_req = self._openai_request(target_model, prompt, json_system, temperature)
            resp = await self._openai_call(
                self._call_openai_sync, {**json_req, "response_format": {"type": "json_object"}}
            )
            in_tok, out_tok = self._openai_usage(resp)
            raw = resp.choices[0].message.content or "{}"

        if issubclass(response_schema, BaseModel):
            return response_schema.model_validate_json(raw), in_tok, out_tok
        return json.loads(raw), in_tok, out_tok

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

        if active_provider == "openai":
            req = self._openai_request(target_model, prompt, system_instruction, temperature, max_output_tokens)
            o_resp = await self._openai_call(self._call_openai_sync, req)
            in_tokens, out_tokens = self._openai_usage(o_resp)
            if budget is not None:
                budget.record_tokens(in_tokens, out_tokens)
            return LLMResult(
                data=(o_resp.choices[0].message.content or "").strip(),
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

        if active_provider == "openai":
            parsed, in_tokens, out_tokens = await self._openai_structured(
                prompt, response_schema, system_instruction, temperature, target_model
            )
            if budget is not None:
                budget.record_tokens(in_tokens, out_tokens)
            return LLMResult(
                data=parsed,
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
