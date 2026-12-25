"""
Research Session Manager & Background LangGraph Runner (W5-1).

Orchestrates concurrent research sessions:
- Launches LangGraph execution as non-blocking asyncio background tasks
- Streams node updates and HITL interrupts to WebSocketManager (W5-2)
- Handles idempotent HITL resume (plan approval, source curation, report review/rewrite)
- Enforces spec 02 error codes: 404 not found, 409 conflict/rewrite limit, 422 validation
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.api.websocket import WebSocketManager
from app.api.websocket import ws_manager as default_ws_manager
from app.config import settings
from app.db.enums import SessionStatus
from app.db.repository import ResearchRepository
from app.graph.workflow import build_research_graph
from app.models.budget import BudgetExhaustedError, SessionBudget, estimate_llm_cost_usd
from app.services.llm_service import LLMService
from app.services.report_sections import (
    detect_report_language,
    translate_report_preserving_citations,
)
from app.tools.cache import (
    get_cached_translation,
    make_translation_source_hash,
    set_cached_translation,
)

logger = logging.getLogger(__name__)


class SessionNotFoundError(KeyError):
    """Raised when a session_id does not exist (HTTP 404)."""


class SessionConflictError(RuntimeError):
    """Raised when a state transition is invalid or rewrite/budget limit reached (HTTP 409)."""


class SessionValidationError(ValueError):
    """Raised when user resume input fails validation (HTTP 422)."""


@dataclass
class SessionRecord:
    """In-memory runtime tracking for an active or completed research session."""

    session_id: str
    research_question: str
    depth: str
    year_range: tuple[int | None, int | None] | None
    status: str = SessionStatus.INITIALIZED.value
    uploaded_files: list[str] = field(default_factory=list)
    priority_urls: list[str] = field(default_factory=list)
    research_goal: str = "technical"
    auto_approve_plan: bool = False
    output_language: str = "auto"
    translated_drafts: dict[str, dict[str, Any]] = field(default_factory=dict)
    pending_interrupt: dict[str, Any] | None = None
    error_message: str | None = None
    last_resumed_interrupt_key: str | None = None
    loop_count: int = 0
    replan_count: int = 0
    max_replans: int = 1
    rewrite_count: int = 0
    max_rewrites: int = 2
    tokens_used: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    coverage_score: float = 0.0
    budget: SessionBudget | None = None
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat().replace("+00:00", "Z"))
    updated_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat().replace("+00:00", "Z"))
    task: asyncio.Task[None] | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    persist_lock: asyncio.Lock = field(default_factory=asyncio.Lock)


DEPTH_TO_MAX_LOOPS = {"quick": 1, "standard": 2, "deep": 3}

# Map LangGraph node completion -> WebSocket event type
NODE_EVENT_MAP = {
    "planner": "PLAN_CREATED",
    "searcher": "PAPERS_FOUND",
    "reader": "READING",
    "extractor": "NODE_COMPLETED",
    "kg_builder": "NODE_COMPLETED",
    "reflector": "NODE_COMPLETED",
    "synthesizer": "NODE_COMPLETED",
}

# Map interrupt payload type -> (SessionStatus, WebSocket event type)
INTERRUPT_TYPE_MAP = {
    "WAITING_PLAN_APPROVAL": (SessionStatus.WAITING_PLAN_APPROVAL.value, "WAITING_APPROVAL"),
    "WAITING_SOURCE_CURATION": (SessionStatus.WAITING_SOURCE_CURATION.value, "WAITING_SOURCE_CURATION"),
    "WAITING_REPORT_APPROVAL": (SessionStatus.WAITING_REPORT_APPROVAL.value, "WAITING_REPORT_APPROVAL"),
}


class ResearchSessionRunner:
    """
    Coordinates multiple concurrent LangGraph sessions with background execution,
    WebSocket event streaming, and idempotent HITL resume.
    """

    def __init__(
        self,
        graph_factory: Callable[[], Any] | None = None,
        ws_manager: WebSocketManager | None = None,
        repository: ResearchRepository | None = None,
    ) -> None:
        self._graph_factory = graph_factory or (lambda: build_research_graph(checkpointer=MemorySaver()))
        self._ws = ws_manager or default_ws_manager
        self._repository: ResearchRepository | None = repository
        self._graph: Any | None = None
        self._sessions: dict[str, SessionRecord] = {}

    @property
    def graph(self) -> Any:
        if self._graph is None:
            self._graph = self._graph_factory()
        return self._graph

    def configure(
        self,
        *,
        graph: Any | None = None,
        repository: ResearchRepository | None = None,
    ) -> None:
        """Configure live production compiled graph (e.g. AsyncPostgresSaver) and DB repository."""
        if graph is not None:
            self._graph = graph
        self._repository = repository

    def reset_for_tests(
        self,
        graph: Any | None = None,
        repository: ResearchRepository | None = None,
    ) -> None:
        """Reset internal session registry, compiled graph, and repository (for tests/demo)."""
        for rec in self._sessions.values():
            if rec.task and not rec.task.done():
                rec.task.cancel()
        self._sessions.clear()
        self._graph = graph
        self._repository = repository

    def get_record(self, session_id: str) -> SessionRecord:
        rec = self._sessions.get(session_id)
        if rec is None:
            raise SessionNotFoundError(f"Research session '{session_id}' not found.")
        return rec

    async def _get_or_restore_record(self, session_id: str) -> SessionRecord:
        """Return in-memory SessionRecord, or rehydrate from PostgreSQL + checkpointer after restart."""
        rec = self._sessions.get(session_id)
        if rec is not None:
            return rec

        if self._repository is None:
            raise SessionNotFoundError(f"Research session '{session_id}' not found.")

        persisted = await asyncio.to_thread(self._repository.get_session, session_id)
        if persisted is None:
            raise SessionNotFoundError(f"Research session '{session_id}' not found.")

        year_from = persisted.get("year_from")
        year_to = persisted.get("year_to")
        year_range = (year_from, year_to) if (year_from is not None or year_to is not None) else None
        depth = str(persisted.get("depth") or "standard")
        max_loops = DEPTH_TO_MAX_LOOPS.get(depth, 2)

        rec = SessionRecord(
            session_id=session_id,
            research_question=str(persisted["research_question"]),
            depth=depth,
            year_range=year_range,
            status=str(persisted["status"]),
            loop_count=int(persisted.get("loop_count") or 0),
            rewrite_count=int(persisted.get("rewrite_count") or 0),
            max_rewrites=settings.max_rewrites,
            tokens_used=int(persisted.get("tokens_used") or 0),
            budget=SessionBudget(
                max_loops=max_loops,
                max_rewrites=settings.max_rewrites,
                tokens_used=int(persisted.get("tokens_used") or 0),
                loop_count=int(persisted.get("loop_count") or 0),
                rewrite_count=int(persisted.get("rewrite_count") or 0),
                elapsed_offset_seconds=float(persisted.get("active_seconds") or 0.0),
            ),
            created_at=str(persisted["created_at"]),
            updated_at=str(persisted["updated_at"]),
        )

        # Hydrate live interrupt & checkpoint values if present in checkpointer
        try:
            state_snap = await self._aget_graph_state(session_id)
            if state_snap is not None:
                values = state_snap.values if isinstance(state_snap.values, dict) else {}
                rec.tokens_used = int(values.get("tokens_used", rec.tokens_used))
                rec.input_tokens = int(values.get("input_tokens", rec.input_tokens))
                rec.output_tokens = int(values.get("output_tokens", rec.output_tokens))
                rec.loop_count = int(values.get("loop_count", rec.loop_count))
                rec.replan_count = int(values.get("replan_count", rec.replan_count))
                rec.rewrite_count = int(values.get("rewrite_count", rec.rewrite_count))
                rec.coverage_score = float(values.get("coverage_score", rec.coverage_score))
                restored_errors = values.get("errors")
                if rec.status == SessionStatus.FAILED.value and isinstance(restored_errors, list) and restored_errors:
                    rec.error_message = str(restored_errors[-1])
                interrupt_val = self._extract_interrupt(state_snap)
                if interrupt_val is not None:
                    rec.pending_interrupt = interrupt_val
        except Exception as exc:
            logger.warning("Could not hydrate checkpoint state for restored session %s: %s", session_id, exc)

        if rec.budget is not None:
            rec.budget.tokens_used = max(rec.budget.tokens_used, rec.tokens_used)
            rec.budget.input_tokens = rec.input_tokens
            rec.budget.output_tokens = rec.output_tokens
            rec.budget.loop_count = rec.loop_count
            rec.budget.rewrite_count = rec.rewrite_count
            if rec.pending_interrupt is not None or rec.status.startswith("WAITING_"):
                rec.budget.pause()

        self._sessions[session_id] = rec
        return rec

    def _config_for(self, session_id: str) -> dict[str, Any]:
        rec = self._sessions.get(session_id)
        configurable: dict[str, Any] = {"thread_id": session_id}
        if rec is not None and rec.budget is not None:
            configurable["budget"] = rec.budget
        return {"configurable": configurable}

    async def _aget_graph_state(self, session_id: str) -> Any:
        """Read graph state asynchronously (supports both AsyncPostgresSaver and MemorySaver)."""
        config = self._config_for(session_id)
        if hasattr(self.graph, "aget_state"):
            return await self.graph.aget_state(config)
        return self.graph.get_state(config)

    async def _persist_session_snapshot(
        self,
        record: SessionRecord,
        *,
        status_override: str | None = None,
    ) -> None:
        if self._repository is None:
            return
        year_from, year_to = record.year_range if record.year_range else (None, None)
        async with record.persist_lock:
            try:
                await asyncio.to_thread(
                    self._repository.upsert_session,
                    session_id=record.session_id,
                    user_query=record.research_question,
                    depth_level=record.depth,
                    year_from=year_from,
                    year_to=year_to,
                    status=status_override or record.status,
                    loop_count=record.loop_count,
                    rewrite_count=record.rewrite_count,
                    tokens_used=record.tokens_used,
                    active_seconds=record.budget.elapsed_seconds if record.budget is not None else 0.0,
                )
            except Exception as exc:
                logger.warning("Failed persisting session %s to DB: %s", record.session_id, exc)

    async def _persist_sources_and_report(
        self,
        record: SessionRecord,
        values: dict[str, Any],
    ) -> None:
        if self._repository is None:
            return
        sid = record.session_id
        raw_sources = values.get("sources") or values.get("sources_found") or []
        serialized_sources: list[dict[str, Any]] = [
            s.model_dump() if hasattr(s, "model_dump") else dict(s) for s in raw_sources
        ]
        approved_raw = values.get("approved_source_ids")
        approved_set = set(approved_raw) if isinstance(approved_raw, list) and approved_raw else None

        async with record.persist_lock:
            if serialized_sources:
                try:
                    await asyncio.to_thread(
                        self._repository.upsert_sources,
                        sid,
                        serialized_sources,
                        approved_set,
                    )
                except Exception as exc:
                    logger.warning("Failed persisting sources for session %s: %s", sid, exc)

            markdown = values.get("final_report") or values.get("report_draft") or values.get("report")
            if markdown:
                in_tok = int(values.get("input_tokens", record.input_tokens))
                out_tok = int(values.get("output_tokens", record.output_tokens))
                est_cost = estimate_llm_cost_usd(in_tok, out_tok)
                eval_scores: dict[str, Any] = {
                    "coverage_score": float(values.get("coverage_score", record.coverage_score)),
                    "sub_question_scores": values.get("sub_question_scores", {}),
                    "loop_count": int(values.get("loop_count", record.loop_count)),
                    "rewrite_count": int(values.get("rewrite_count", record.rewrite_count)),
                    "tokens_used": int(values.get("tokens_used", record.tokens_used)),
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "estimated_cost_usd": round(est_cost, 6) if est_cost is not None else None,
                    "citation_audit": values.get("citation_audit", {}),
                }
                try:
                    await asyncio.to_thread(
                        self._repository.upsert_final_report,
                        session_id=sid,
                        markdown_content=str(markdown),
                        citations=serialized_sources,
                        evaluation_scores=eval_scores,
                    )
                except Exception as exc:
                    logger.warning("Failed persisting report for session %s: %s", sid, exc)

    async def start_session(
        self,
        question: str,
        depth: str = "standard",
        year_from: int | None = None,
        year_to: int | None = None,
        uploaded_files: list[str] | None = None,
        priority_urls: list[str] | None = None,
        session_id: str | None = None,
        research_goal: str = "technical",
        auto_approve_plan: bool = False,
        output_language: str = "auto",
    ) -> SessionRecord:
        """Create a new research session and launch the LangGraph pipeline in the background."""
        sid = session_id or str(uuid.uuid4())
        year_range = (year_from, year_to) if (year_from is not None or year_to is not None) else None
        max_loops = DEPTH_TO_MAX_LOOPS.get(depth, 2)
        cleaned_urls = [u.strip() for u in (priority_urls or []) if u and u.strip()]

        record = SessionRecord(
            session_id=sid,
            research_question=question,
            depth=depth,
            year_range=year_range,
            status=SessionStatus.INITIALIZED.value,
            uploaded_files=list(uploaded_files or []),
            priority_urls=cleaned_urls,
            research_goal=research_goal,
            auto_approve_plan=auto_approve_plan,
            output_language=output_language,
            max_rewrites=settings.max_rewrites,
            budget=SessionBudget(
                max_loops=max_loops,
                max_rewrites=settings.max_rewrites,
            ),
        )
        self._sessions[sid] = record
        await self._persist_session_snapshot(record)

        initial_state: dict[str, Any] = {
            "session_id": sid,
            "research_question": question,
            "depth": depth,
            "year_range": year_range,
            "user_uploaded_files": list(record.uploaded_files),
            "priority_urls": list(record.priority_urls),
            "output_language": output_language,
            "research_plan": [],
            "plan_approved": False,
            "normalized_topic": "",
            "scope_status": "in_scope",
            "scope_warning": None,
            "research_goal": research_goal,
            "research_domain": "",
            "auto_approve_plan": auto_approve_plan,
            "plan_feedback": None,
            "replan_count": 0,
            "sources": [],
            "sources_found": [],
            "approved_source_ids": [],
            "documents": [],
            "documents_read": [],
            "findings": [],
            "extracted_findings": [],
            "entities": [],
            "coverage_score": 0.0,
            "sub_question_scores": {},
            "knowledge_gaps": [],
            "reflection_summary": "",
            "loop_count": 0,
            "max_loops": max_loops,
            "report": None,
            "report_draft": None,
            "final_report": None,
            "report_approved": False,
            "review_feedback": None,
            "rewrite_count": 0,
            "max_rewrites": settings.max_rewrites,
            "rewrite_sections": [],
            "citation_audit": {},
            "draft_history": [],
            "rewrite_warning": None,
            "targeted_re_search_active": False,
            "targeted_re_search_queries": [],
            "targeted_new_source_ids": [],
            "report_language": "",
            "tokens_used": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "status": SessionStatus.PLANNING.value,
            "errors": [],
        }

        record.status = SessionStatus.PLANNING.value
        record.task = asyncio.create_task(
            self._run_graph_step(record, initial_state),
            name=f"research-session-{sid[:8]}",
        )
        return record

    def attach_uploaded_file(self, session_id: str, file_path: str) -> None:
        """Attach a validated uploaded PDF path to an existing session."""
        rec = self.get_record(session_id)
        if file_path not in rec.uploaded_files:
            rec.uploaded_files.append(file_path)

    async def _run_graph_step(self, record: SessionRecord, graph_input: Any) -> None:
        """Execute graph.astream until completion, interrupt, failure, or cancellation."""
        sid = record.session_id
        config = self._config_for(sid)

        try:
            async for chunk in self.graph.astream(graph_input, config=config, stream_mode="updates"):
                if not isinstance(chunk, dict):
                    continue
                for node_name, update in chunk.items():
                    if node_name == "__interrupt__":
                        continue
                    record.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
                    if isinstance(update, dict):
                        if "status" in update and update["status"]:
                            incoming_status = str(update["status"])
                            # Set WAITING_* and terminal statuses atomically after checkpoint/DB persistence
                            if not incoming_status.startswith("WAITING_") and incoming_status not in (
                                SessionStatus.COMPLETED.value,
                                SessionStatus.FAILED.value,
                                SessionStatus.CANCELLED.value,
                            ):
                                record.status = incoming_status
                        if "tokens_used" in update:
                            record.tokens_used = int(update["tokens_used"])
                        if "input_tokens" in update:
                            record.input_tokens = int(update["input_tokens"])
                        if "output_tokens" in update:
                            record.output_tokens = int(update["output_tokens"])
                        if "loop_count" in update:
                            record.loop_count = int(update["loop_count"])
                        if "replan_count" in update:
                            record.replan_count = int(update["replan_count"])
                        if "rewrite_count" in update:
                            record.rewrite_count = int(update["rewrite_count"])
                        if "coverage_score" in update:
                            record.coverage_score = float(update["coverage_score"])

                    # Skip misleading domain progress events (e.g. "PLAN_CREATED" with 0 sub-questions)
                    # when a node immediately terminated the run via FAILED/CANCELLED.
                    node_terminal = isinstance(update, dict) and str(update.get("status") or "") in (
                        SessionStatus.FAILED.value,
                        SessionStatus.CANCELLED.value,
                    )
                    if not node_terminal:
                        # Emit node completion + domain event
                        event_type = NODE_EVENT_MAP.get(node_name, "NODE_COMPLETED")
                        payload: dict[str, Any] = {"node": node_name, "status": record.status}
                        if node_name == "planner" and isinstance(update, dict):
                            plan = update.get("research_plan", [])
                            payload["plan"] = [
                                sq.model_dump() if hasattr(sq, "model_dump") else sq for sq in plan
                            ]
                            if update.get("research_domain"):
                                payload["domain"] = update["research_domain"]
                            if update.get("normalized_topic"):
                                payload["normalized_topic"] = update["normalized_topic"]
                            if update.get("scope_status"):
                                payload["scope_status"] = update["scope_status"]
                        elif node_name == "searcher" and isinstance(update, dict):
                            sources = update.get("sources") or update.get("sources_found") or []
                            payload["count"] = len(sources)
                            payload["sources"] = [
                                s.model_dump() if hasattr(s, "model_dump") else s for s in sources
                            ]

                        await self._ws.emit(sid, event_type, payload)

                    if isinstance(update, dict) and "tokens_used" in update:
                        await self._ws.emit(
                            sid,
                            "TOKEN_USAGE",
                            {
                                "tokens_used": record.tokens_used,
                                "token_budget": settings.session_token_budget,
                                "loop_count": record.loop_count,
                                "rewrite_count": record.rewrite_count,
                            },
                        )

            # Inspect final or interrupted state
            state_snap = await self._aget_graph_state(sid)
            values = state_snap.values if state_snap else {}
            if isinstance(values, dict):
                record.tokens_used = int(values.get("tokens_used", record.tokens_used))
                record.input_tokens = int(values.get("input_tokens", record.input_tokens))
                record.output_tokens = int(values.get("output_tokens", record.output_tokens))
                record.loop_count = int(values.get("loop_count", record.loop_count))
                record.replan_count = int(values.get("replan_count", record.replan_count))
                record.rewrite_count = int(values.get("rewrite_count", record.rewrite_count))
                record.coverage_score = float(values.get("coverage_score", record.coverage_score))

            # Check if paused at an interrupt — persist to DB before exposing WAITING_* status
            interrupt_val = self._extract_interrupt(state_snap)
            if interrupt_val is not None:
                int_type = str(interrupt_val.get("type", ""))
                mapped_status, ws_event = INTERRUPT_TYPE_MAP.get(
                    int_type, (record.status, int_type or "WAITING_APPROVAL")
                )
                if record.budget is not None:
                    record.budget.pause()  # waiting for the user must not consume the session timeout
                record.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
                await self._persist_session_snapshot(record, status_override=mapped_status)
                if isinstance(values, dict):
                    await self._persist_sources_and_report(record, values)
                record.pending_interrupt = interrupt_val
                record.status = mapped_status
                await self._ws.emit(sid, ws_event, interrupt_val)
                return

            # Graph finished without interrupt — persist to DB before exposing terminal status
            record.pending_interrupt = None
            raw_final = (
                str(values.get("status", SessionStatus.COMPLETED.value))
                if isinstance(values, dict)
                else SessionStatus.COMPLETED.value
            )
            terminal_status = (
                raw_final
                if raw_final in (SessionStatus.FAILED.value, SessionStatus.CANCELLED.value)
                else SessionStatus.COMPLETED.value
            )
            record.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
            await self._persist_session_snapshot(record, status_override=terminal_status)
            if isinstance(values, dict):
                await self._persist_sources_and_report(record, values)
            record.status = terminal_status

            if terminal_status == SessionStatus.FAILED.value:
                errors = values.get("errors", []) if isinstance(values, dict) else []
                err_msg = str(errors[-1]) if errors else "Research session failed."
                record.error_message = err_msg
                await self._ws.emit(
                    sid,
                    "ERROR",
                    {"message": err_msg, "errors": errors},
                )
            elif terminal_status == SessionStatus.CANCELLED.value:
                await self._ws.emit(sid, "RESEARCH_COMPLETED", {"status": "CANCELLED"})
            else:
                await self._ws.emit(
                    sid,
                    "RESEARCH_COMPLETED",
                    {
                        "status": SessionStatus.COMPLETED.value,
                        "tokens_used": record.tokens_used,
                        "coverage_score": record.coverage_score,
                    },
                )

        except asyncio.CancelledError:
            record.status = SessionStatus.CANCELLED.value
            record.pending_interrupt = None
            record.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
            await self._persist_session_snapshot(record)
            logger.info("Background task cancelled for session %s", sid)
            raise
        except Exception as exc:
            logger.exception("Unhandled error in session %s: %s", sid, exc)
            record.status = SessionStatus.FAILED.value
            record.error_message = str(exc)
            record.pending_interrupt = None
            record.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
            await self._persist_session_snapshot(record)
            await self._ws.emit(sid, "ERROR", {"message": str(exc)})

    @staticmethod
    def _extract_interrupt(state_snap: Any) -> dict[str, Any] | None:
        if state_snap is None or not getattr(state_snap, "tasks", None):
            return None
        for task in state_snap.tasks:
            interrupts = getattr(task, "interrupts", None)
            if interrupts:
                val = interrupts[0].value
                return val if isinstance(val, dict) else {"value": val}
        return None

    async def resume_session(
        self,
        session_id: str,
        action: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Idempotently resume a paused HITL checkpoint.

        Validation rules (Spec 01 & 02):
        - Unknown session -> 404 (SessionNotFoundError)
        - Terminal session -> 409 (SessionConflictError)
        - HITL 1 modify: 3-5 non-empty sub-questions (else 422)
        - HITL 2 approve: >= 1 approved_ids if candidate sources exist (else 422)
        - HITL 3 rewrite: non-empty feedback (else 422); rewrite_count < max_rewrites (else 409)
        - Idempotent: repeating an identical resume while already resumed returns current status.
        """
        rec = await self._get_or_restore_record(session_id)
        data = dict(payload or {})

        async with rec.lock:
            if rec.status in (SessionStatus.COMPLETED.value, SessionStatus.CANCELLED.value, SessionStatus.FAILED.value):
                raise SessionConflictError(f"Session '{session_id}' is already in terminal state '{rec.status}'.")

            # Wait briefly if background task is finishing up its transition into an interrupt
            if rec.pending_interrupt is None and rec.task is not None and not rec.task.done():
                # Idempotent check: if the same action was already submitted, return current status
                if rec.last_resumed_interrupt_key is not None:
                    return self.get_status(session_id)
                raise SessionConflictError(f"Session '{session_id}' is currently running and not waiting for input.")

            if rec.pending_interrupt is None:
                # Already resumed idempotently
                return self.get_status(session_id)

            int_type = str(rec.pending_interrupt.get("type", ""))
            resume_payload: dict[str, Any] = {"action": action}

            if action == "cancel":
                resume_payload = {"action": "cancel"}
            elif int_type == "WAITING_PLAN_APPROVAL":
                if rec.uploaded_files:
                    resume_payload["uploaded_files"] = list(rec.uploaded_files)
                if action == "modify":
                    plan_items = data.get("plan") or data.get("modified_plan") or []
                    valid_items = [
                        item for item in plan_items if isinstance(item, dict) and str(item.get("question", "")).strip()
                    ]
                    if len(valid_items) < 3 or len(valid_items) > 5:
                        raise SessionValidationError(
                            "Research plan must contain between 3 and 5 non-empty sub-questions."
                        )
                    resume_payload["plan"] = valid_items
                elif action == "replan":
                    feedback = str(data.get("feedback") or data.get("comment") or "").strip()
                    if not feedback:
                        raise SessionValidationError("Replan feedback must not be empty.")
                    effective_replans = max(
                        rec.replan_count,
                        int(rec.pending_interrupt.get("replan_count", 0)),
                    )
                    if effective_replans >= rec.max_replans:
                        raise SessionConflictError(
                            f"Maximum replan limit ({rec.max_replans}) reached. Please approve, modify, or cancel."
                        )
                    resume_payload["feedback"] = feedback
                elif action != "approve":
                    raise SessionValidationError(f"Unsupported action '{action}' for plan approval.")

            elif int_type == "WAITING_SOURCE_CURATION":
                if action == "approve":
                    candidates = rec.pending_interrupt.get("sources", [])
                    approved_ids = data.get("approved_source_ids") or data.get("approved_ids") or []
                    if candidates and not approved_ids:
                        raise SessionValidationError("Please select at least 1 source to continue.")
                    resume_payload["approved_ids"] = list(approved_ids)
                else:
                    raise SessionValidationError(f"Unsupported action '{action}' for source curation.")

            elif int_type == "WAITING_REPORT_APPROVAL":
                if action == "rewrite":
                    feedback = str(data.get("feedback") or data.get("comment") or "").strip()
                    if not feedback:
                        raise SessionValidationError("Rewrite feedback must not be empty.")
                    if rec.rewrite_count >= rec.max_rewrites:
                        raise SessionConflictError(
                            f"Maximum rewrite limit ({rec.max_rewrites}) reached. Please approve or cancel."
                        )
                    rewrite_mode = str(data.get("rewrite_mode") or "rewrite_only")
                    if rewrite_mode not in ("rewrite_only", "re_search"):
                        raise SessionValidationError(
                            f"Unsupported rewrite_mode '{rewrite_mode}'; expected 'rewrite_only' or 're_search'."
                        )
                    if rewrite_mode == "re_search":
                        remaining = max(
                            0,
                            (
                                rec.budget.session_token_budget
                                if rec.budget is not None
                                else settings.session_token_budget
                            )
                            - max(rec.tokens_used, rec.budget.tokens_used if rec.budget is not None else 0),
                        )
                        if remaining < 20_000:
                            raise SessionConflictError(
                                f"Ngân sách token còn lại ({remaining:,} < 20,000) không đủ để tìm thêm nguồn mới. "
                                "Vui lòng chọn chế độ chỉ viết lại từ nguồn hiện có hoặc phê duyệt bản hiện tại."
                            )
                    resume_payload["feedback"] = feedback
                    resume_payload["sections"] = list(data.get("sections") or [])
                    resume_payload["rewrite_mode"] = rewrite_mode
                elif action == "approve":
                    selected_version = data.get("selected_version")
                    selected_language = data.get("selected_language")
                    if selected_version is not None:
                        resume_payload["selected_version"] = int(selected_version)
                    if selected_language in ("vi", "en"):
                        history = rec.pending_interrupt.get("draft_history") or []
                        resolved_ver = (
                            int(selected_version)
                            if selected_version is not None
                            else (len(history) - 1 if history else 0)
                        )
                        cached = rec.translated_drafts.get(f"v{resolved_ver}_{selected_language}")
                        if cached and cached.get("markdown_content"):
                            resume_payload["selected_markdown"] = cached["markdown_content"]
                            resume_payload["selected_language"] = selected_language
                else:
                    raise SessionValidationError(f"Unsupported action '{action}' for report review.")

            # Mark interrupt consumed before spawning resume task (guarantees idempotency)
            rec.last_resumed_interrupt_key = (
                f"{int_type}:{rec.loop_count}:{rec.replan_count}:{rec.rewrite_count}:{action}"
            )
            rec.pending_interrupt = None
            rec.status = (
                SessionStatus.CANCELLED.value
                if action == "cancel"
                else SessionStatus.PLANNING.value
                if int_type == "WAITING_PLAN_APPROVAL" and action == "replan"
                else SessionStatus.SEARCHING.value
                if int_type == "WAITING_PLAN_APPROVAL"
                else SessionStatus.READING.value
                if int_type == "WAITING_SOURCE_CURATION"
                else SessionStatus.SEARCHING.value
                if int_type == "WAITING_REPORT_APPROVAL"
                and action == "rewrite"
                and resume_payload.get("rewrite_mode") == "re_search"
                else SessionStatus.SYNTHESIZING.value
            )
            rec.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
            if action == "cancel":
                await self._persist_session_snapshot(rec)
            elif rec.budget is not None:
                rec.budget.resume()

            rec.task = asyncio.create_task(
                self._run_graph_step(rec, Command(resume=resume_payload)),
                name=f"research-resume-{session_id[:8]}",
            )

        return self.get_status(session_id)

    async def cancel_session(self, session_id: str) -> dict[str, Any]:
        """Cancel an active or paused research session."""
        rec = await self._get_or_restore_record(session_id)
        async with rec.lock:
            if rec.task is not None and not rec.task.done():
                rec.task.cancel()
            rec.status = SessionStatus.CANCELLED.value
            rec.pending_interrupt = None
            rec.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")

        await self._persist_session_snapshot(rec)
        await self._ws.emit(session_id, "RESEARCH_COMPLETED", {"status": SessionStatus.CANCELLED.value})
        return self.get_status(session_id)

    async def aget_status(self, session_id: str) -> dict[str, Any]:
        """Async session status lookup with PostgreSQL restart recovery."""
        await self._get_or_restore_record(session_id)
        return self.get_status(session_id)

    def get_status(self, session_id: str) -> dict[str, Any]:
        """Return safe session status snapshot (including pending HITL interrupt if any)."""
        rec = self.get_record(session_id)
        return {
            "session_id": rec.session_id,
            "research_question": rec.research_question,
            "depth": rec.depth,
            "status": rec.status,
            "loop_count": rec.loop_count,
            "rewrite_count": rec.rewrite_count,
            "max_rewrites": rec.max_rewrites,
            "tokens_used": rec.tokens_used,
            "token_budget": settings.session_token_budget,
            "coverage_score": rec.coverage_score,
            "pending_interrupt": rec.pending_interrupt,
            "error_message": rec.error_message,
            "created_at": rec.created_at,
            "updated_at": rec.updated_at,
        }

    async def translate_report(
        self,
        session_id: str,
        target_language: Literal["vi", "en"],
        version: int | None = None,
        *,
        llm: LLMService | None = None,
    ) -> dict[str, Any]:
        """
        On-demand Protected-Token report translation (v1.1 P4 — Mục 8, Option B).
        Allowed when session is paused at HITL 3 (`WAITING_REPORT_APPROVAL`) or `COMPLETED`.
        Uses `record.translated_drafts` cache (0 repeat LLM calls) and enforces >= 8,000 remaining tokens.
        """
        rec = await self._get_or_restore_record(session_id)

        async with rec.lock:
            if rec.status not in (
                SessionStatus.WAITING_REPORT_APPROVAL.value,
                SessionStatus.COMPLETED.value,
            ):
                raise SessionConflictError(
                    f"Cannot translate report while session '{session_id}' is in status '{rec.status}'."
                )

            try:
                state_snap = await self._aget_graph_state(session_id)
            except Exception:
                state_snap = None
            values = state_snap.values if (state_snap and isinstance(state_snap.values, dict)) else {}

            history = list(values.get("draft_history") or [])
            if not history and rec.pending_interrupt:
                history = list(rec.pending_interrupt.get("draft_history") or [])

            raw_sources = list(values.get("sources") or values.get("sources_found") or [])
            if not raw_sources:
                report_fallback = await self.aget_report_data(session_id)
                if report_fallback:
                    raw_sources = list(report_fallback.get("citations") or [])

            # Resolve version, source markdown, and cache key.
            # When session is COMPLETED and caller did not pin a historical version,
            # always translate the actual finalized `final_report` (respecting any HITL 3 rollback!).
            use_final_published = rec.status == SessionStatus.COMPLETED.value and version is None
            if use_final_published:
                source_markdown = str(
                    values.get("final_report")
                    or values.get("report_draft")
                    or values.get("report")
                    or ""
                )
                if not source_markdown:
                    report_fallback = await self.aget_report_data(session_id)
                    if report_fallback:
                        source_markdown = str(report_fallback.get("markdown_content") or "")
                resolved_ver = len(history) - 1 if history else 0
                cache_key = f"final_{target_language}"
            elif history:
                resolved_ver = version if version is not None else len(history) - 1
                matched_entry = next(
                    (e for e in history if int(e.get("version", -1)) == resolved_ver),
                    None,
                )
                if matched_entry is None:
                    raise SessionValidationError(f"Draft version v{resolved_ver} not found.")
                source_markdown = str(matched_entry.get("markdown") or "")
                cache_key = f"v{resolved_ver}_{target_language}"
            else:
                resolved_ver = 0 if version is None else version
                if resolved_ver != 0:
                    raise SessionValidationError(f"Draft version v{resolved_ver} not found.")
                source_markdown = str(
                    values.get("final_report")
                    or values.get("report_draft")
                    or values.get("report")
                    or (rec.pending_interrupt.get("report_draft") if rec.pending_interrupt else "")
                    or ""
                )
                if not source_markdown:
                    report_fallback = await self.aget_report_data(session_id)
                    if report_fallback:
                        source_markdown = str(report_fallback.get("markdown_content") or "")
                cache_key = f"v{resolved_ver}_{target_language}"

            if not source_markdown.strip():
                raise SessionConflictError("No report content available yet to translate.")

            # Short-circuit if already in target_language (0 LLM calls)
            current_lang = detect_report_language(source_markdown)
            if current_lang == target_language:
                return {
                    "session_id": session_id,
                    "version": resolved_ver,
                    "target_language": target_language,
                    "markdown_content": source_markdown,
                    "cached": True,
                    "citations_preserved": True,
                    "missing_citations": [],
                    "warning": None,
                    "tokens_used": 0,
                }

            # Cache hit (in-memory or persistent SQLite surviving restarts) -> instant return with 0 LLM calls
            source_hash = make_translation_source_hash(source_markdown)
            mem_cached = rec.translated_drafts.get(cache_key)
            if mem_cached and mem_cached.get("_source_hash", source_hash) == source_hash:
                return {
                    **{k: v for k, v in mem_cached.items() if k != "_source_hash"},
                    "cached": True,
                    "tokens_used": 0,
                }

            disk_cached = await asyncio.to_thread(
                get_cached_translation,
                session_id,
                cache_key,
                target_language,
                source_markdown,
            )
            if disk_cached is not None:
                rec.translated_drafts[cache_key] = {**disk_cached, "_source_hash": source_hash}
                return {
                    **disk_cached,
                    "cached": True,
                    "tokens_used": 0,
                }

            # Token budget check (>= 8,000 remaining tokens required)
            budget_limit = (
                rec.budget.session_token_budget
                if rec.budget is not None
                else settings.session_token_budget
            )
            consumed = max(rec.tokens_used, rec.budget.tokens_used if rec.budget is not None else 0)
            remaining = max(0, budget_limit - consumed)
            if remaining < 8_000:
                raise SessionConflictError(
                    f"Ngân sách token còn lại ({remaining:,} < 8,000) không đủ để dịch báo cáo."
                )

            try:
                tr_res = await translate_report_preserving_citations(
                    markdown=source_markdown,
                    sources=raw_sources,
                    target_language=target_language,
                    llm=llm,
                    budget=rec.budget,
                )
            except BudgetExhaustedError as exc:
                raise SessionConflictError(str(exc)) from exc

            rec.tokens_used += tr_res.total_tokens
            rec.input_tokens += tr_res.input_tokens
            rec.output_tokens += tr_res.output_tokens
            rec.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")

            payload: dict[str, Any] = {
                "session_id": session_id,
                "version": resolved_ver,
                "target_language": target_language,
                "markdown_content": tr_res.markdown,
                "cached": False,
                "citations_preserved": tr_res.citations_preserved,
                "missing_citations": tr_res.missing_citations,
                "warning": tr_res.warning,
                "tokens_used": tr_res.total_tokens,
            }
            rec.translated_drafts[cache_key] = {**payload, "_source_hash": source_hash}
            await asyncio.to_thread(
                set_cached_translation,
                session_id,
                cache_key,
                target_language,
                source_markdown,
                payload,
            )

            await self._ws.emit(
                session_id,
                "TOKEN_USAGE",
                {
                    "tokens_used": rec.tokens_used,
                    "token_budget": budget_limit,
                    "loop_count": rec.loop_count,
                    "rewrite_count": rec.rewrite_count,
                },
            )
            return payload

    async def aget_report_data(
        self,
        session_id: str,
        *,
        lang: str | None = None,
    ) -> dict[str, Any] | None:
        """Async report lookup supporting AsyncPostgresSaver checkpoints, cached translations, and PostgreSQL fallback."""
        rec = await self._get_or_restore_record(session_id)
        try:
            state_snap = await self._aget_graph_state(session_id)
        except Exception:
            state_snap = None
        values = state_snap.values if (state_snap and isinstance(state_snap.values, dict)) else {}

        markdown = values.get("final_report") or values.get("report_draft") or values.get("report")
        if markdown:
            if lang in ("vi", "en") and detect_report_language(str(markdown)) != lang:
                history = list(values.get("draft_history") or [])
                latest_ver = len(history) - 1 if history else 0
                source_md_str = str(markdown)
                source_hash = make_translation_source_hash(source_md_str)

                cached = rec.translated_drafts.get(f"final_{lang}") or rec.translated_drafts.get(
                    f"v{latest_ver}_{lang}"
                )
                if cached and cached.get("_source_hash", source_hash) != source_hash:
                    cached = None

                if not cached:
                    for slot in (f"final_{lang}", f"v{latest_ver}_{lang}"):
                        disk_cached = await asyncio.to_thread(
                            get_cached_translation,
                            session_id,
                            slot,
                            lang,
                            source_md_str,
                        )
                        if disk_cached is not None:
                            cached = {**disk_cached, "_source_hash": source_hash}
                            rec.translated_drafts[slot] = cached
                            break

                if not cached:
                    cached = next(
                        (
                            v
                            for v in reversed(list(rec.translated_drafts.values()))
                            if v.get("target_language") == lang
                            and v.get("_source_hash", source_hash) == source_hash
                        ),
                        None,
                    )
                if cached and cached.get("markdown_content"):
                    markdown = cached["markdown_content"]
            raw_sources = values.get("sources") or values.get("sources_found") or []
            citations: list[dict[str, Any]] = [
                s.model_dump() if hasattr(s, "model_dump") else dict(s) for s in raw_sources
            ]
            in_tok = int(values.get("input_tokens", rec.input_tokens))
            out_tok = int(values.get("output_tokens", rec.output_tokens))
            est_cost = estimate_llm_cost_usd(in_tok, out_tok)
            return {
                "session_id": rec.session_id,
                "status": rec.status,
                "markdown_content": markdown,
                "citations": citations,
                "evaluation_scores": {
                    "coverage_score": float(values.get("coverage_score", rec.coverage_score)),
                    "sub_question_scores": values.get("sub_question_scores", {}),
                    "loop_count": int(values.get("loop_count", rec.loop_count)),
                    "rewrite_count": int(values.get("rewrite_count", rec.rewrite_count)),
                    "tokens_used": int(values.get("tokens_used", rec.tokens_used)),
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "estimated_cost_usd": round(est_cost, 6) if est_cost is not None else None,
                    "citation_audit": values.get("citation_audit", {}),
                },
            }

        if self._repository is not None:
            return await asyncio.to_thread(self._repository.get_final_report, session_id)
        return None

    def get_report_data(self, session_id: str) -> dict[str, Any] | None:
        """Synchronous report lookup (for MemorySaver / unit tests)."""
        rec = self.get_record(session_id)
        state_snap = self.graph.get_state(self._config_for(session_id))
        values = state_snap.values if (state_snap and isinstance(state_snap.values, dict)) else {}

        markdown = values.get("final_report") or values.get("report_draft") or values.get("report")
        if not markdown:
            return None

        raw_sources = values.get("sources") or values.get("sources_found") or []
        citations: list[dict[str, Any]] = [
            s.model_dump() if hasattr(s, "model_dump") else dict(s) for s in raw_sources
        ]
        in_tok = int(values.get("input_tokens", rec.input_tokens))
        out_tok = int(values.get("output_tokens", rec.output_tokens))
        est_cost = estimate_llm_cost_usd(in_tok, out_tok)

        return {
            "session_id": rec.session_id,
            "status": rec.status,
            "markdown_content": markdown,
            "citations": citations,
            "evaluation_scores": {
                "coverage_score": float(values.get("coverage_score", rec.coverage_score)),
                "sub_question_scores": values.get("sub_question_scores", {}),
                "loop_count": int(values.get("loop_count", rec.loop_count)),
                "rewrite_count": int(values.get("rewrite_count", rec.rewrite_count)),
                "tokens_used": int(values.get("tokens_used", rec.tokens_used)),
                "input_tokens": in_tok,
                "output_tokens": out_tok,
                "estimated_cost_usd": round(est_cost, 6) if est_cost is not None else None,
                "citation_audit": values.get("citation_audit", {}),
            },
        }


# Singleton session runner
session_runner = ResearchSessionRunner()
