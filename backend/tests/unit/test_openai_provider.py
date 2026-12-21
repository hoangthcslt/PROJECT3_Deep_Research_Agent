"""
Unit tests for the optional OpenAI provider (LLM_PROVIDER=openai, EMBEDDING_PROVIDER=openai).

100% offline: the OpenAI client is replaced by small fakes.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import httpx
import openai
import pytest
from pydantic import BaseModel

from app.config import settings
from app.models.budget import SessionBudget
from app.services.embedding_service import EmbeddingService
from app.services.llm_service import LLMService, _is_transient_error


class _Answer(BaseModel):
    claim: str
    score: int


def _usage(prompt: int, completion: int) -> SimpleNamespace:
    return SimpleNamespace(prompt_tokens=prompt, completion_tokens=completion)


def _completion(content: str | None = None, parsed: Any = None, refusal: str | None = None) -> SimpleNamespace:
    message = SimpleNamespace(content=content, parsed=parsed, refusal=refusal)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=_usage(120, 30))


class _FakeCompletions:
    def __init__(self) -> None:
        self.create_calls: list[dict[str, Any]] = []
        self.parse_calls: list[dict[str, Any]] = []
        self.parse_error: Exception | None = None

    def create(self, **kwargs: Any) -> SimpleNamespace:
        self.create_calls.append(kwargs)
        if kwargs.get("response_format") == {"type": "json_object"}:
            return _completion(content='{"claim": "RAG helps", "score": 7}')
        return _completion(content="  Báo cáo tổng hợp  ")

    def parse(self, **kwargs: Any) -> SimpleNamespace:
        self.parse_calls.append(kwargs)
        if self.parse_error is not None:
            raise self.parse_error
        return _completion(parsed=_Answer(claim="RAG helps", score=9))


class _FakeOpenAI:
    def __init__(self) -> None:
        self.completions = _FakeCompletions()
        self.chat = SimpleNamespace(completions=self.completions)


def _bad_request(message: str) -> openai.BadRequestError:
    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    return openai.BadRequestError(message, response=httpx.Response(400, request=req), body=None)


def test_provider_resolves_openai_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "llm_provider", "OpenAI")
    monkeypatch.setattr(settings, "openai_model", "gpt-test-mini")
    service = LLMService()
    assert service.provider == "openai"
    assert service._resolve_model(None, "openai") == "gpt-test-mini"


@pytest.mark.asyncio
async def test_generate_text_records_tokens_and_strips_output() -> None:
    fake = _FakeOpenAI()
    service = LLMService(model="gpt-4.1-mini", openai_client=fake)  # type: ignore[arg-type]
    budget = SessionBudget()

    result = await service.generate_text("Viết báo cáo", system_instruction="Bạn là trợ lý", budget=budget)

    assert result.data == "Báo cáo tổng hợp"
    assert (result.input_tokens, result.output_tokens) == (120, 30)
    assert budget.tokens_used == 150
    call = fake.completions.create_calls[0]
    assert call["messages"][0] == {"role": "system", "content": "Bạn là trợ lý"}
    assert call["temperature"] == 0.2
    assert "reasoning_effort" not in call


@pytest.mark.asyncio
async def test_reasoning_models_send_effort_instead_of_temperature(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "openai_reasoning_effort", "low")
    fake = _FakeOpenAI()
    service = LLMService(model="gpt-5-mini", openai_client=fake)  # type: ignore[arg-type]

    await service.generate_text("hello", max_output_tokens=500)

    call = fake.completions.create_calls[0]
    assert "temperature" not in call
    assert call["reasoning_effort"] == "low"
    assert call["max_completion_tokens"] == 500


@pytest.mark.asyncio
async def test_generate_structured_uses_strict_schema() -> None:
    fake = _FakeOpenAI()
    service = LLMService(model="gpt-4.1-mini", openai_client=fake)  # type: ignore[arg-type]

    result = await service.generate_structured("Extract", response_schema=_Answer)

    assert isinstance(result.data, _Answer)
    assert result.data.score == 9
    assert fake.completions.parse_calls[0]["response_format"] is _Answer
    assert not fake.completions.create_calls


@pytest.mark.asyncio
async def test_generate_structured_falls_back_to_json_mode_when_schema_rejected() -> None:
    fake = _FakeOpenAI()
    fake.completions.parse_error = _bad_request("Invalid schema: 'default' is not permitted")
    service = LLMService(model="gpt-4.1-mini", openai_client=fake)  # type: ignore[arg-type]

    result = await service.generate_structured("Extract", response_schema=_Answer)

    assert result.data == _Answer(claim="RAG helps", score=7)
    fallback = fake.completions.create_calls[0]
    assert fallback["response_format"] == {"type": "json_object"}
    assert "JSON Schema" in fallback["messages"][0]["content"]


@pytest.mark.asyncio
async def test_generate_structured_raises_on_refusal() -> None:
    fake = _FakeOpenAI()
    fake.completions.parse = lambda **_: _completion(refusal="cannot help")  # type: ignore[method-assign]
    service = LLMService(model="gpt-4.1-mini", openai_client=fake)  # type: ignore[arg-type]

    with pytest.raises(RuntimeError, match="refused"):
        await service.generate_structured("Extract", response_schema=_Answer)


def test_insufficient_quota_is_not_retried_but_rate_limit_is() -> None:
    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    resp = httpx.Response(429, request=req)
    quota = openai.RateLimitError("quota", response=resp, body={"code": "insufficient_quota"})
    spike = openai.RateLimitError("slow down", response=resp, body={"code": "rate_limit_exceeded"})
    assert _is_transient_error(quota) is False
    assert _is_transient_error(spike) is True


@pytest.mark.asyncio
async def test_openai_embeddings_request_768_dimensions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "embedding_provider", "openai")
    monkeypatch.setattr(settings, "openai_embedding_model", "text-embedding-3-small")
    calls: list[dict[str, Any]] = []

    def _create(**kwargs: Any) -> SimpleNamespace:
        calls.append(kwargs)
        data = [SimpleNamespace(index=i, embedding=[0.1] * kwargs["dimensions"]) for i in range(len(kwargs["input"]))]
        return SimpleNamespace(data=list(reversed(data)))

    service = EmbeddingService(dimension=768, use_cache=False)
    service._openai_client = SimpleNamespace(embeddings=SimpleNamespace(create=_create))  # type: ignore[assignment]

    vectors = await service.embed_texts(["chunk a", "chunk b"])
    query = await service.embed_single("câu hỏi")

    assert len(vectors) == 2 and all(len(v) == 768 for v in vectors)
    assert len(query) == 768
    assert calls[0]["model"] == "text-embedding-3-small"
    assert calls[0]["dimensions"] == 768


@pytest.mark.asyncio
async def test_unsupported_temperature_is_dropped_and_remembered() -> None:
    import importlib

    llm_module = importlib.import_module("app.services.llm_service")

    llm_module._OPENAI_UNSUPPORTED_PARAMS.pop("future-reasoner", None)
    fake = _FakeOpenAI()
    original_parse = fake.completions.parse

    def _parse(**kwargs: Any) -> SimpleNamespace:
        if "temperature" in kwargs:
            fake.completions.parse_calls.append(kwargs)
            raise _bad_request("Unsupported value: 'temperature' does not support 0.0 with this model.")
        return original_parse(**kwargs)

    fake.completions.parse = _parse  # type: ignore[method-assign]
    service = LLMService(model="future-reasoner", openai_client=fake)  # type: ignore[arg-type]

    first = await service.generate_structured("Extract", response_schema=_Answer)
    assert first.data.score == 9
    assert not fake.completions.create_calls  # no JSON-mode fallback needed
    calls_after_first = len(fake.completions.parse_calls)

    await service.generate_structured("Extract again", response_schema=_Answer)
    # Second call goes straight through without temperature (remembered per model).
    assert "temperature" not in fake.completions.parse_calls[-1]
    assert len(fake.completions.parse_calls) == calls_after_first + 1
    llm_module._OPENAI_UNSUPPORTED_PARAMS.pop("future-reasoner", None)
