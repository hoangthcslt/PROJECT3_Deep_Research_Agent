"""
Integration test for LLMService with real Gemini API key (W3-6).
Run manually: pytest -m integration
"""

from __future__ import annotations

import pytest
from pydantic import BaseModel

from app.models.budget import SessionBudget
from app.services.llm_service import llm_service


class TechTopic(BaseModel):
    title: str
    category: str


@pytest.mark.integration
async def test_live_gemini_generate_text() -> None:
    budget = SessionBudget(session_token_budget=50_000)
    result = await llm_service.generate_text(
        prompt="Reply with the exact phrase 'MOWSIS_OK'.",
        budget=budget,
    )
    assert "MOWSIS_OK" in result.data
    assert result.input_tokens > 0
    assert result.output_tokens > 0
    assert budget.tokens_used > 0


@pytest.mark.integration
async def test_live_gemini_generate_structured() -> None:
    budget = SessionBudget(session_token_budget=50_000)
    result = await llm_service.generate_structured(
        prompt="Provide a title and category for 'Attention Is All You Need'.",
        response_schema=TechTopic,
        budget=budget,
    )
    assert isinstance(result.data, TechTopic)
    assert len(result.data.title) > 0
    assert len(result.data.category) > 0
    assert budget.tokens_used > 0
