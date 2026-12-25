"""
SessionBudget tracker for Mowsis Deep Research Agent.

Enforces hard budget limits per session (spec 00 & 02):
- Token budget: <= 150,000 total tokens per session
- Max loops: <= 3 reflector loops
- Max rewrites: <= 2 HITL3 report rewrites
- Timeout: <= 300 seconds of agent working time (paused while waiting at HITL checkpoints)
Breaching any hard limit raises `BudgetExhaustedError` (session moves to FAILED).

Also tracks soft per-session search / read caps (Q6 decision):
- Tavily calls (default 4)
- Scholar calls (default 6)
- Documents read (default 8)
Hitting soft caps logs warnings and returns False, but does not abort the session.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, Field

from app.config import settings

# Reference pricing for Gemini 2.5 Flash (docs/spec/03_changes_from_old_report.md #7)
GEMINI_FLASH_INPUT_USD_PER_MILLION = 0.30
GEMINI_FLASH_OUTPUT_USD_PER_MILLION = 2.50

# Reference pricing documented in backend/.env.example for the default OpenAI model
OPENAI_LUNA_INPUT_USD_PER_MILLION = 0.10
OPENAI_LUNA_OUTPUT_USD_PER_MILLION = 0.50


def estimate_gemini_cost_usd(
    input_tokens: int,
    output_tokens: int,
    *,
    input_rate_per_million: float = GEMINI_FLASH_INPUT_USD_PER_MILLION,
    output_rate_per_million: float = GEMINI_FLASH_OUTPUT_USD_PER_MILLION,
) -> float:
    """
    Estimate USD cost from separate input and output token counts.
    Default rates match Spec 03 for Gemini 2.5 Flash ($0.30/1M in, $2.50/1M out).
    """
    in_cost = (max(0, input_tokens) / 1_000_000.0) * input_rate_per_million
    out_cost = (max(0, output_tokens) / 1_000_000.0) * output_rate_per_million
    return in_cost + out_cost


def estimate_llm_cost_usd(
    input_tokens: int,
    output_tokens: int,
    *,
    provider: str | None = None,
    model: str | None = None,
) -> float | None:
    """
    Estimate USD cost using documented reference rates for the active provider/model.

    Returns `None` instead of silently applying Gemini pricing when no reference rate
    is documented for the configured provider/model (e.g., Claude or custom OpenAI models).
    """
    active_provider = (provider or settings.llm_provider or "gemini").strip().lower()
    if active_provider == "gemini":
        return estimate_gemini_cost_usd(input_tokens, output_tokens)
    if active_provider == "openai":
        active_model = (model or settings.openai_model or "").strip().lower().rsplit("/", 1)[-1]
        if active_model.startswith("gpt-6-luna"):
            return estimate_gemini_cost_usd(
                input_tokens,
                output_tokens,
                input_rate_per_million=OPENAI_LUNA_INPUT_USD_PER_MILLION,
                output_rate_per_million=OPENAI_LUNA_OUTPUT_USD_PER_MILLION,
            )
    return None


class BudgetExhaustedError(RuntimeError):
    """Raised when a hard session budget constraint is breached."""

    def __init__(self, reason: str, metric: str, current: int | float, limit: int | float) -> None:
        super().__init__(f"Session budget exhausted: {reason} ({current} > {limit})")
        self.reason = reason
        self.metric = metric
        self.current = current
        self.limit = limit


def _clock() -> float:
    """Monotonic clock used for the session timeout (patched in tests to simulate waiting)."""
    return time.monotonic()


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
    start_time: float = Field(default_factory=lambda: _clock())
    # Timeout counts agent working time only: the clock is paused while a HITL checkpoint
    # waits for the user, and `elapsed_offset_seconds` carries active time across restarts.
    paused_at: float | None = None
    paused_total_seconds: float = 0.0
    elapsed_offset_seconds: float = 0.0

    # ── Soft Limits (Q6 decision) ──
    max_tavily_calls: int = Field(default_factory=lambda: settings.max_tavily_calls)
    current_tavily_calls: int = 0

    max_scholar_calls: int = Field(default_factory=lambda: settings.max_scholar_calls)
    current_scholar_calls: int = 0

    max_documents_to_read: int = Field(default_factory=lambda: settings.max_documents_to_read)
    current_documents_read: int = 0

    @property
    def elapsed_seconds(self) -> float:
        """Active (non-paused) seconds spent on this session, including time carried over after restore."""
        now = self.paused_at if self.paused_at is not None else _clock()
        return self.elapsed_offset_seconds + (now - self.start_time - self.paused_total_seconds)

    @property
    def is_paused(self) -> bool:
        return self.paused_at is not None

    def pause(self) -> None:
        """Stop the timeout clock while the session waits for human input (HITL)."""
        if self.paused_at is None:
            self.paused_at = _clock()

    def resume(self) -> None:
        """Restart the timeout clock when the user resumes a HITL checkpoint."""
        if self.paused_at is not None:
            self.paused_total_seconds += _clock() - self.paused_at
            self.paused_at = None

    @property
    def remaining_tokens(self) -> int:
        """Remaining token headroom before hitting hard `session_token_budget`."""
        return max(0, self.session_token_budget - self.tokens_used)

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

    @property
    def estimated_cost_usd(self) -> float | None:
        """Estimated USD cost using documented reference rates for the active provider, or None."""
        return estimate_llm_cost_usd(self.input_tokens, self.output_tokens)

    def get_summary(self) -> dict[str, Any]:
        """Return structured summary of session budget consumption."""
        est_cost = self.estimated_cost_usd
        return {
            "tokens_used": f"{self.tokens_used}/{self.session_token_budget}",
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "estimated_cost_usd": round(est_cost, 6) if est_cost is not None else None,
            "loop_count": f"{self.loop_count}/{self.max_loops}",
            "rewrite_count": f"{self.rewrite_count}/{self.max_rewrites}",
            "elapsed_seconds": round(self.elapsed_seconds, 2),
            "timeout_seconds": self.session_timeout_seconds,
            "tavily_calls": f"{self.current_tavily_calls}/{self.max_tavily_calls}",
            "scholar_calls": f"{self.current_scholar_calls}/{self.max_scholar_calls}",
            "documents_read": f"{self.current_documents_read}/{self.max_documents_to_read}",
        }


def resolve_session_budget(
    state: Mapping[str, Any],
    config: Mapping[str, Any] | None = None,
    explicit_budget: SessionBudget | None = None,
) -> SessionBudget:
    """
    Resolve the active `SessionBudget` for a LangGraph node invocation.

    Priority:
    1. Explicit `budget` injected directly (unit tests / custom callers)
    2. Shared `SessionBudget` attached in `config["configurable"]["budget"]` (runtime)
    3. State-derived `SessionBudget` enforcing hard token/loop/rewrite caps even without config
    """
    if explicit_budget is not None:
        return explicit_budget

    if config is not None:
        configurable = config.get("configurable")
        if isinstance(configurable, Mapping):
            cfg_budget = configurable.get("budget")
            if isinstance(cfg_budget, SessionBudget):
                return cfg_budget

    return SessionBudget(
        max_loops=int(state.get("max_loops") or settings.max_loops),
        max_rewrites=int(state.get("max_rewrites") or settings.max_rewrites),
        tokens_used=int(state.get("tokens_used") or 0),
        input_tokens=int(state.get("input_tokens") or 0),
        output_tokens=int(state.get("output_tokens") or 0),
        loop_count=int(state.get("loop_count") or 0),
        rewrite_count=int(state.get("rewrite_count") or 0),
    )
