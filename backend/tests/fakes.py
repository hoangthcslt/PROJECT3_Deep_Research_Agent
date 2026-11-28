"""
Test doubles shared by unit tests.

`FakeLLM` returns pre-queued responses in order and records every prompt it receives.
It will be wired into `llm_service` (W3-6) so nodes can be tested without network.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any


@dataclass
class FakeLLMCall:
    """One recorded call to the fake LLM."""

    messages: Any
    kwargs: dict[str, Any]


@dataclass
class FakeLLM:
    """Deterministic LLM stand-in: pops queued responses, records calls."""

    responses: deque[Any] = field(default_factory=deque)
    calls: list[FakeLLMCall] = field(default_factory=list)
    tokens_per_call: int = 0

    def queue(self, *responses: Any) -> FakeLLM:
        self.responses.extend(responses)
        return self

    async def ainvoke(self, messages: Any, **kwargs: Any) -> Any:
        self.calls.append(FakeLLMCall(messages=messages, kwargs=kwargs))
        if not self.responses:
            raise AssertionError("FakeLLM called more times than responses were queued")
        response = self.responses.popleft()
        if isinstance(response, BaseException):
            raise response
        return response

    @property
    def call_count(self) -> int:
        return len(self.calls)
