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
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.api.websocket import WebSocketManager
from app.api.websocket import ws_manager as default_ws_manager
from app.config import settings
from app.db.enums import SessionStatus
from app.graph.workflow import build_research_graph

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
    pending_interrupt: dict[str, Any] | None = None
    last_resumed_interrupt_key: str | None = None
    loop_count: int = 0
    rewrite_count: int = 0
    max_rewrites: int = 2
    tokens_used: int = 0
    coverage_score: float = 0.0
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat().replace("+00:00", "Z"))
    updated_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat().replace("+00:00", "Z"))
    task: asyncio.Task[None] | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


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
    ) -> None:
        self._graph_factory = graph_factory or (lambda: build_research_graph(checkpointer=MemorySaver()))
        self._ws = ws_manager or default_ws_manager
        self._graph: Any | None = None
        self._sessions: dict[str, SessionRecord] = {}

    @property
    def graph(self) -> Any:
        if self._graph is None:
            self._graph = self._graph_factory()
        return self._graph

    def reset_for_tests(self, graph: Any | None = None) -> None:
        """Reset internal session registry and compiled graph (for unit tests)."""
        for rec in self._sessions.values():
            if rec.task and not rec.task.done():
                rec.task.cancel()
        self._sessions.clear()
        self._graph = graph

    def get_record(self, session_id: str) -> SessionRecord:
        rec = self._sessions.get(session_id)
        if rec is None:
            raise SessionNotFoundError(f"Research session '{session_id}' not found.")
        return rec

    def _config_for(self, session_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": session_id}}

    async def start_session(
        self,
        question: str,
        depth: str = "standard",
        year_from: int | None = None,
        year_to: int | None = None,
        uploaded_files: list[str] | None = None,
        session_id: str | None = None,
    ) -> SessionRecord:
        """Create a new research session and launch the LangGraph pipeline in the background."""
        sid = session_id or str(uuid.uuid4())
        year_range = (year_from, year_to) if (year_from is not None or year_to is not None) else None
        max_loops = DEPTH_TO_MAX_LOOPS.get(depth, 2)

        record = SessionRecord(
            session_id=sid,
            research_question=question,
            depth=depth,
            year_range=year_range,
            status=SessionStatus.INITIALIZED.value,
            uploaded_files=list(uploaded_files or []),
            max_rewrites=settings.max_rewrites,
        )
        self._sessions[sid] = record

        initial_state: dict[str, Any] = {
            "session_id": sid,
            "research_question": question,
            "depth": depth,
            "year_range": year_range,
            "user_uploaded_files": list(record.uploaded_files),
            "research_plan": [],
            "plan_approved": False,
            "sources": [],
            "sources_found": [],
            "approved_source_ids": [],
            "documents": [],
            "documents_read": [],
            "findings": [],
            "extracted_findings": [],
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
            "tokens_used": 0,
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
                            # Only set WAITING_* statuses atomically when pending_interrupt is captured
                            if not incoming_status.startswith("WAITING_"):
                                record.status = incoming_status
                        if "tokens_used" in update:
                            record.tokens_used = int(update["tokens_used"])
                        if "loop_count" in update:
                            record.loop_count = int(update["loop_count"])
                        if "rewrite_count" in update:
                            record.rewrite_count = int(update["rewrite_count"])
                        if "coverage_score" in update:
                            record.coverage_score = float(update["coverage_score"])

                    # Emit node completion + domain event
                    event_type = NODE_EVENT_MAP.get(node_name, "NODE_COMPLETED")
                    payload: dict[str, Any] = {"node": node_name, "status": record.status}
                    if node_name == "planner" and isinstance(update, dict):
                        plan = update.get("research_plan", [])
                        payload["plan"] = [
                            sq.model_dump() if hasattr(sq, "model_dump") else sq for sq in plan
                        ]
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
            state_snap = self.graph.get_state(config)
            values = state_snap.values if state_snap else {}
            if isinstance(values, dict):
                record.tokens_used = int(values.get("tokens_used", record.tokens_used))
                record.loop_count = int(values.get("loop_count", record.loop_count))
                record.rewrite_count = int(values.get("rewrite_count", record.rewrite_count))
                record.coverage_score = float(values.get("coverage_score", record.coverage_score))

            # Check if paused at an interrupt
            interrupt_val = self._extract_interrupt(state_snap)
            if interrupt_val is not None:
                int_type = str(interrupt_val.get("type", ""))
                mapped_status, ws_event = INTERRUPT_TYPE_MAP.get(
                    int_type, (record.status, int_type or "WAITING_APPROVAL")
                )
                record.status = mapped_status
                record.pending_interrupt = interrupt_val
                record.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
                await self._ws.emit(sid, ws_event, interrupt_val)
                return

            # Graph finished without interrupt
            record.pending_interrupt = None
            final_status = str(values.get("status", SessionStatus.COMPLETED.value)) if isinstance(values, dict) else SessionStatus.COMPLETED.value
            record.status = final_status
            record.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")

            if final_status == SessionStatus.FAILED.value:
                errors = values.get("errors", []) if isinstance(values, dict) else []
                await self._ws.emit(
                    sid,
                    "ERROR",
                    {"message": errors[-1] if errors else "Research session failed.", "errors": errors},
                )
            elif final_status == SessionStatus.CANCELLED.value:
                await self._ws.emit(sid, "RESEARCH_COMPLETED", {"status": "CANCELLED"})
            else:
                record.status = SessionStatus.COMPLETED.value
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
            logger.info("Background task cancelled for session %s", sid)
            raise
        except Exception as exc:
            logger.exception("Unhandled error in session %s: %s", sid, exc)
            record.status = SessionStatus.FAILED.value
            record.pending_interrupt = None
            record.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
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
        rec = self.get_record(session_id)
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
                    resume_payload["feedback"] = feedback
                    resume_payload["sections"] = list(data.get("sections") or [])
                elif action != "approve":
                    raise SessionValidationError(f"Unsupported action '{action}' for report review.")

            # Mark interrupt consumed before spawning resume task (guarantees idempotency)
            rec.last_resumed_interrupt_key = f"{int_type}:{rec.loop_count}:{rec.rewrite_count}:{action}"
            rec.pending_interrupt = None
            rec.status = (
                SessionStatus.CANCELLED.value
                if action == "cancel"
                else SessionStatus.SEARCHING.value
                if int_type == "WAITING_PLAN_APPROVAL"
                else SessionStatus.READING.value
                if int_type == "WAITING_SOURCE_CURATION"
                else SessionStatus.SYNTHESIZING.value
                if action == "rewrite"
                else SessionStatus.COMPLETED.value
            )
            rec.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")

            rec.task = asyncio.create_task(
                self._run_graph_step(rec, Command(resume=resume_payload)),
                name=f"research-resume-{session_id[:8]}",
            )

        return self.get_status(session_id)

    async def cancel_session(self, session_id: str) -> dict[str, Any]:
        """Cancel an active or paused research session."""
        rec = self.get_record(session_id)
        async with rec.lock:
            if rec.task is not None and not rec.task.done():
                rec.task.cancel()
            rec.status = SessionStatus.CANCELLED.value
            rec.pending_interrupt = None
            rec.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")

        await self._ws.emit(session_id, "RESEARCH_COMPLETED", {"status": SessionStatus.CANCELLED.value})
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
            "created_at": rec.created_at,
            "updated_at": rec.updated_at,
        }

    def get_report_data(self, session_id: str) -> dict[str, Any] | None:
        """Retrieve synthesized report, sources/citations, and evaluation metadata."""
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
            },
        }


# Singleton session runner
session_runner = ResearchSessionRunner()
