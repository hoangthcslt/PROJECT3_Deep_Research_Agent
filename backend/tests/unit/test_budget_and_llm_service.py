"""
Unit tests for SessionBudget and LLMService (W3-6).
No network used; LLM client is faked.
"""

from __future__ import annotations

import time
from types import SimpleNamespace
from typing import Any

import pytest
from google.genai.errors import APIError
from pydantic import BaseModel

from app.models.budget import BudgetExhaustedError, SessionBudget
from app.services.llm_service import LLMResult, LLMService

# ── SessionBudget Tests ──


def test_session_budget_initial_state() -> None:
    budget = SessionBudget()
    assert budget.session_token_budget == 150_000
    assert budget.max_loops == 3
    assert budget.max_rewrites == 2
    assert budget.session_timeout_seconds == 300
    assert budget.tokens_used == 0
    assert budget.loop_count == 0
    assert budget.rewrite_count == 0


def test_session_budget_records_tokens_and_raises_at_ceiling() -> None:
    budget = SessionBudget(session_token_budget=1000)
    budget.record_tokens(300, 200)
    assert budget.tokens_used == 500
    assert budget.input_tokens == 300
    assert budget.output_tokens == 200

    # Next call breaches 1000 ceiling
    with pytest.raises(BudgetExhaustedError) as exc_info:
        budget.record_tokens(400, 200)
    assert "Token budget exceeded" in str(exc_info.value)
    assert exc_info.value.metric == "tokens_used"


def test_session_budget_pre_check_prevents_overflow() -> None:
    budget = SessionBudget(session_token_budget=1000)
    budget.record_tokens(400, 400)  # 800 used

    # Still ok with small estimate
    budget.check_hard_limits(estimated_tokens=100)

    # Rejects call when estimate exceeds remaining 200 tokens
    with pytest.raises(BudgetExhaustedError) as exc_info:
        budget.check_hard_limits(estimated_tokens=300)
    assert "Token budget exceeded" in str(exc_info.value)


def test_session_budget_loop_counter_limit() -> None:
    budget = SessionBudget(max_loops=3)
    budget.record_loop()  # 1
    budget.record_loop()  # 2
    budget.record_loop()  # 3
    with pytest.raises(BudgetExhaustedError) as exc_info:
        budget.record_loop()  # 4
    assert "Loop limit exceeded" in str(exc_info.value)
    assert exc_info.value.metric == "loop_count"


def test_session_budget_rewrite_counter_limit() -> None:
    budget = SessionBudget(max_rewrites=2)
    budget.record_rewrite()  # 1
    budget.record_rewrite()  # 2
    with pytest.raises(BudgetExhaustedError) as exc_info:
        budget.record_rewrite()  # 3
    assert "Rewrite limit exceeded" in str(exc_info.value)
    assert exc_info.value.metric == "rewrite_count"


def test_session_budget_timeout_limit() -> None:
    budget = SessionBudget(session_timeout_seconds=5)
    # Simulate time passing by altering start_time
    budget.start_time = time.monotonic() - 10.0
    with pytest.raises(BudgetExhaustedError) as exc_info:
        budget.check_hard_limits()
    assert "Timeout limit reached" in str(exc_info.value)


def test_session_budget_soft_caps_do_not_raise() -> None:
    budget = SessionBudget(max_tavily_calls=2, max_scholar_calls=1, max_documents_to_read=1)

    assert budget.increment_tavily() is True
    assert budget.increment_tavily() is True
    assert budget.increment_tavily() is False  # Soft cap reached, returns False, does not raise!

    assert budget.increment_scholar() is True
    assert budget.increment_scholar() is False

    assert budget.increment_document_read() is True
    assert budget.increment_document_read() is False

    # Hard limits are still intact and passed
    budget.check_hard_limits()


# ── LLMService Tests ──


class _MockUsage:
    def __init__(self, prompt: int = 15, candidates: int = 25) -> None:
        self.prompt_token_count = prompt
        self.candidates_token_count = candidates


class _FakeModelsService:
    def __init__(self, responses: list[Any]) -> None:
        self.responses = list(responses)
        self.call_count = 0

    def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
        self.call_count += 1
        if not self.responses:
            raise AssertionError("No more responses queued in _FakeModelsService")
        resp = self.responses.pop(0)
        if isinstance(resp, Exception):
            raise resp
        return resp


class SampleSchema(BaseModel):
    title: str
    score: float


async def test_llm_service_generate_text_success() -> None:
    mock_resp = SimpleNamespace(
        text="Executive summary of research findings.",
        usage_metadata=_MockUsage(prompt=100, candidates=150),
    )
    fake_client = SimpleNamespace(models=_FakeModelsService([mock_resp]))
    service = LLMService(client=fake_client, model="test-model")

    budget = SessionBudget()
    result = await service.generate_text(
        prompt="Synthesize findings",
        system_instruction="Be concise",
        budget=budget,
    )

    assert isinstance(result, LLMResult)
    assert result.data == "Executive summary of research findings."
    assert result.input_tokens == 100
    assert result.output_tokens == 150
    assert result.total_tokens == 250
    assert budget.tokens_used == 250


async def test_llm_service_pre_checks_budget_before_calling() -> None:
    # Set budget already at ceiling
    budget = SessionBudget(session_token_budget=500)
    budget.record_tokens(250, 250)  # at 500

    fake_client = SimpleNamespace(models=_FakeModelsService([]))
    service = LLMService(client=fake_client)

    # Trying to run when token budget is already at ceiling must raise immediately
    # without making any calls to the client
    budget.tokens_used = 501  # breached
    with pytest.raises(BudgetExhaustedError):
        await service.generate_text("test prompt", budget=budget)
    assert fake_client.models.call_count == 0


async def test_llm_service_generate_structured_pydantic() -> None:
    parsed_sample = SampleSchema(title="Graph RAG Analysis", score=0.95)
    mock_resp = SimpleNamespace(
        parsed=parsed_sample,
        text=parsed_sample.model_dump_json(),
        usage_metadata=_MockUsage(prompt=80, candidates=40),
    )
    fake_client = SimpleNamespace(models=_FakeModelsService([mock_resp]))
    service = LLMService(client=fake_client)

    budget = SessionBudget()
    res = await service.generate_structured(
        prompt="Analyze data",
        response_schema=SampleSchema,
        budget=budget,
    )

    assert isinstance(res.data, SampleSchema)
    assert res.data.title == "Graph RAG Analysis"
    assert res.data.score == 0.95
    assert budget.tokens_used == 120


async def test_llm_service_retries_transient_error() -> None:
    transient_error = APIError(
        code=429,
        response_json={"message": "Resource exhausted rate limit"},
        response=None,
    )
    success_resp = SimpleNamespace(
        text="Recovered response after retry",
        usage_metadata=_MockUsage(prompt=10, candidates=20),
    )

    # First call fails with 429, second call succeeds
    fake_client = SimpleNamespace(models=_FakeModelsService([transient_error, success_resp]))
    service = LLMService(client=fake_client)

    res = await service.generate_text("Prompt needing retry")
    assert res.data == "Recovered response after retry"
    assert fake_client.models.call_count == 2


# ── Claude / Anthropic Provider Tests ──


class _FakeAnthropicMessages:
    def __init__(self, responses: list[Any]) -> None:
        self.responses = list(responses)
        self.call_count = 0
        self.last_kwargs: dict[str, Any] = {}

    def create(self, **kwargs: Any) -> Any:
        self.call_count += 1
        self.last_kwargs = kwargs
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def parse(self, **kwargs: Any) -> Any:
        return self.create(**kwargs)


async def test_llm_service_claude_generate_text_and_budget() -> None:
    fake_resp = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="Claude synthesized answer.")],
        usage=SimpleNamespace(input_tokens=120, output_tokens=45),
    )
    fake_messages = _FakeAnthropicMessages([fake_resp])
    fake_anthropic = SimpleNamespace(messages=fake_messages)

    service = LLMService(provider="claude", model="claude-haiku-5-5", anthropic_client=fake_anthropic)
    budget = SessionBudget()

    res = await service.generate_text(
        prompt="Summarize transformers",
        system_instruction="Be concise",
        budget=budget,
    )

    assert res.data == "Claude synthesized answer."
    assert res.input_tokens == 120
    assert res.output_tokens == 45
    assert res.total_tokens == 165
    assert res.model == "claude-haiku-5-5"
    assert budget.tokens_used == 165
    assert fake_messages.last_kwargs["system"] == "Be concise"


async def test_llm_service_claude_generate_structured_native_parse() -> None:
    expected = SampleSchema(title="Claude Structured Result", score=0.91)
    fake_resp = SimpleNamespace(
        parsed_output=expected,
        content=[SimpleNamespace(type="text", text=expected.model_dump_json())],
        usage=SimpleNamespace(input_tokens=90, output_tokens=30),
    )
    fake_messages = _FakeAnthropicMessages([fake_resp])
    fake_anthropic = SimpleNamespace(messages=fake_messages)

    service = LLMService(provider="claude", model="claude-sonnet-5-5", anthropic_client=fake_anthropic)
    budget = SessionBudget()

    res = await service.generate_structured(
        prompt="Judge claim faithfulness",
        response_schema=SampleSchema,
        budget=budget,
    )

    assert isinstance(res.data, SampleSchema)
    assert res.data.title == "Claude Structured Result"
    assert res.data.score == 0.91
    assert budget.tokens_used == 120
    assert fake_messages.last_kwargs["output_format"] is SampleSchema


def test_get_judge_llm_service_prefers_claude_when_key_present(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.llm_service import get_judge_llm_service

    monkeypatch.setattr("app.config.settings.claude_api_key", "fake-claude-key")
    monkeypatch.setattr("app.config.settings.claude_judge_model", "claude-sonnet-5-5")
    judge = get_judge_llm_service()
    assert judge.provider == "claude"
    assert judge._resolve_model(None, judge.provider) == "claude-sonnet-5-5"
