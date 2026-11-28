"""
SessionBudget tracker for Mowsis Deep Research Agent.

Enforces hard budget limits per session (spec 00 & 02):
- Token budget: <= 150,000 total tokens per session
- Max loops: <= 3 reflector loops
- Max rewrites: <= 2 HITL3 report rewrites
- Timeout: <= 300 seconds elapsed wall-clock time
Breaching any hard limit raises `BudgetExhaustedError` (session moves to FAILED).

Also tracks soft per-session search / read caps (Q6 decision):
- Tavily calls (default 4)
- Scholar calls (default 6)
- Documents read (default 8)
Hitting soft caps logs warnings and returns False, but does not abort the session.
"""

from __future__ import annotations

import time
from typing import Any

from pydantic import BaseModel, Field

from app.config import settings


class BudgetExhaustedError(RuntimeError):
    """Raised when a hard session budget constraint is breached."""

    def __init__(self, reason: str, metric: str, current: int | float, limit: int | float) -> None:
        super().__init__(f"Session budget exhausted: {reason} ({current} > {limit})")
        self.reason = reason
        self.metric = metric
        self.current = current
        self.limit = limit


class SessionBudget(BaseModel):
    """Tracks and enforces resource limits for a single research session."""

    # ── Hard Limits (Spec 00 & 02) ──
    session_token_budget: int = Field(default_factory=lambda: settings.session_token_budget)
    max_loops: int = Field(default_factory=lambda: settings.max_loops)
    max_rewrites: int = Field(default_factory=lambda: settings.max_rewrites)
    session_timeout_seconds: int = Field(default_factory=lambda: settings.session_timeout_seconds)

    # ── Hard Metrics Counters ──
    tokens_used: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    loop_count: int = 0
    rewrite_count: int = 0
    start_time: float = Field(default_factory=time.monotonic)

    # ── Soft Limits (Q6 decision) ──
    max_tavily_calls: int = Field(default_factory=lambda: settings.max_tavily_calls)
    current_tavily_calls: int = 0

    max_scholar_calls: int = Field(default_factory=lambda: settings.max_scholar_calls)
    current_scholar_calls: int = 0

    max_documents_to_read: int = Field(default_factory=lambda: settings.max_documents_to_read)
    current_documents_read: int = 0

    @property
    def elapsed_seconds(self) -> float:
        """Elapsed wall-clock time in seconds since session budget started."""
        return time.monotonic() - self.start_time

    def check_hard_limits(self, estimated_tokens: int = 0) -> None:
        """
        Validate all hard constraints before invoking external services / LLMs.
        Raises `BudgetExhaustedError` immediately if any constraint is breached.
        """
        elapsed = self.elapsed_seconds
        if elapsed > self.session_timeout_seconds:
            raise BudgetExhaustedError(
                reason="Timeout limit reached",
                metric="timeout_seconds",
                current=round(elapsed, 1),
                limit=self.session_timeout_seconds,
            )

        projected_tokens = self.tokens_used + estimated_tokens
        if projected_tokens > self.session_token_budget:
            raise BudgetExhaustedError(
                reason="Token budget exceeded",
                metric="tokens_used",
                current=projected_tokens,
                limit=self.session_token_budget,
            )

        if self.loop_count > self.max_loops:
            raise BudgetExhaustedError(
                reason="Loop limit exceeded",
                metric="loop_count",
                current=self.loop_count,
                limit=self.max_loops,
            )

        if self.rewrite_count > self.max_rewrites:
            raise BudgetExhaustedError(
                reason="Rewrite limit exceeded",
                metric="rewrite_count",
                current=self.rewrite_count,
                limit=self.max_rewrites,
            )

    def record_tokens(self, in_tokens: int, out_tokens: int) -> None:
        """Record token consumption reported by LLM `usage_metadata`."""
        total = in_tokens + out_tokens
        self.input_tokens += in_tokens
        self.output_tokens += out_tokens
        self.tokens_used += total
        if self.tokens_used > self.session_token_budget:
            raise BudgetExhaustedError(
                reason="Token budget exceeded",
                metric="tokens_used",
                current=self.tokens_used,
                limit=self.session_token_budget,
            )

    def record_loop(self) -> None:
        """Increment reflector loop iteration counter."""
        self.loop_count += 1
        if self.loop_count > self.max_loops:
            raise BudgetExhaustedError(
                reason="Loop limit exceeded",
                metric="loop_count",
                current=self.loop_count,
                limit=self.max_loops,
            )

    def record_rewrite(self) -> None:
        """Increment HITL3 report rewrite counter."""
        self.rewrite_count += 1
        if self.rewrite_count > self.max_rewrites:
            raise BudgetExhaustedError(
                reason="Rewrite limit exceeded",
                metric="rewrite_count",
                current=self.rewrite_count,
                limit=self.max_rewrites,
            )

    # ── Soft Caps (Does not fail session, returns False / raises soft indicator) ──

    def can_search_tavily(self) -> bool:
        return self.current_tavily_calls < self.max_tavily_calls

    def increment_tavily(self) -> bool:
        if not self.can_search_tavily():
            return False
        self.current_tavily_calls += 1
        return True

    def can_search_scholar(self) -> bool:
        return self.current_scholar_calls < self.max_scholar_calls

    def increment_scholar(self) -> bool:
        if not self.can_search_scholar():
            return False
        self.current_scholar_calls += 1
        return True

    def can_read_document(self) -> bool:
        return self.current_documents_read < self.max_documents_to_read

    def increment_document_read(self) -> bool:
        if not self.can_read_document():
            return False
        self.current_documents_read += 1
        return True

    def get_summary(self) -> dict[str, Any]:
        """Return structured summary of session budget consumption."""
        return {
            "tokens_used": f"{self.tokens_used}/{self.session_token_budget}",
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "loop_count": f"{self.loop_count}/{self.max_loops}",
            "rewrite_count": f"{self.rewrite_count}/{self.max_rewrites}",
            "elapsed_seconds": round(self.elapsed_seconds, 2),
            "timeout_seconds": self.session_timeout_seconds,
            "tavily_calls": f"{self.current_tavily_calls}/{self.max_tavily_calls}",
            "scholar_calls": f"{self.current_scholar_calls}/{self.max_scholar_calls}",
            "documents_read": f"{self.current_documents_read}/{self.max_documents_to_read}",
        }
