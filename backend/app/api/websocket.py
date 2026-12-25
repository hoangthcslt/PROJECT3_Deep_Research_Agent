"""
WebSocket Manager & Endpoint for real-time research progress streaming (W5-2).

Spec compliance:
- docs/spec/02_data_and_api.md (WS /ws/{session_id}, event envelope v1, last_event_id replay)
- docs/plan.md (Appendix A.4, W5-2: event buffer, replay, heartbeat, Windows event loop safe)
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections import deque
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)
router = APIRouter()

EVENT_SCHEMA_VERSION = 1
MAX_BUFFERED_EVENTS_PER_SESSION = 500
DEFAULT_HEARTBEAT_INTERVAL_SECONDS = 25.0


class WebSocketManager:
    """
    Manages WebSocket connections, per-session monotonic event IDs,
    bounded event replay buffers, and broadcast delivery.
    """

    def __init__(
        self,
        max_buffer_size: int = MAX_BUFFERED_EVENTS_PER_SESSION,
        heartbeat_interval: float = DEFAULT_HEARTBEAT_INTERVAL_SECONDS,
    ) -> None:
        self._max_buffer_size = max_buffer_size
        self._heartbeat_interval = heartbeat_interval
        self._connections: dict[str, set[WebSocket]] = {}
        self._buffers: dict[str, deque[dict[str, Any]]] = {}
        self._counters: dict[str, int] = {}

    def _next_event_id(self, session_id: str) -> int:
        next_id = self._counters.get(session_id, 0) + 1
        self._counters[session_id] = next_id
        return next_id

    def build_event(
        self,
        session_id: str,
        event_type: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Construct a v1 WebSocket event envelope with monotonic event_id."""
        return {
            "v": EVENT_SCHEMA_VERSION,
            "event_id": self._next_event_id(session_id),
            "session_id": session_id,
            "type": event_type,
            "ts": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "payload": payload or {},
        }

    def get_buffered_events(
        self,
        session_id: str,
        last_event_id: int = 0,
    ) -> list[dict[str, Any]]:
        """Return buffered events with event_id strictly greater than last_event_id."""
        buf = self._buffers.get(session_id)
        if not buf:
            return []
        return [evt for evt in buf if evt["event_id"] > last_event_id]

    async def connect(
        self,
        session_id: str,
        websocket: WebSocket,
        last_event_id: int = 0,
    ) -> None:
        """Accept a WebSocket connection and replay any missed events."""
        await websocket.accept()
        self._connections.setdefault(session_id, set()).add(websocket)
        logger.info(
            "WebSocket connected: session=%s last_event_id=%d (active=%d)",
            session_id,
            last_event_id,
            len(self._connections[session_id]),
        )

        # Replay missed events in order
        missed = self.get_buffered_events(session_id, last_event_id=last_event_id)
        for event in missed:
            await websocket.send_text(json.dumps(event, ensure_ascii=False))

    def disconnect(self, session_id: str, websocket: WebSocket) -> None:
        """Remove a WebSocket from the active session subscriber set."""
        conns = self._connections.get(session_id)
        if conns is not None:
            conns.discard(websocket)
            if not conns:
                self._connections.pop(session_id, None)

    async def emit(
        self,
        session_id: str,
        event_type: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Record an event into the session buffer and broadcast to all connected clients.
        Dead sockets are automatically cleaned up.
        """
        event = self.build_event(session_id, event_type, payload)
        buf = self._buffers.setdefault(session_id, deque(maxlen=self._max_buffer_size))
        buf.append(event)

        conns = list(self._connections.get(session_id, ()))
        if not conns:
            return event

        serialized = json.dumps(event, ensure_ascii=False)
        dead: list[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_text(serialized)
            except Exception as exc:
                logger.warning("Failed sending WS event to %s: %s", session_id, exc)
                dead.append(ws)

        for ws in dead:
            self.disconnect(session_id, ws)

        return event

    async def send_heartbeat(self, session_id: str, websocket: WebSocket) -> None:
        """Send an unbuffered heartbeat frame to keep the connection alive."""
        frame = {
            "v": EVENT_SCHEMA_VERSION,
            "event_id": 0,
            "session_id": session_id,
            "type": "HEARTBEAT",
            "ts": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "payload": {},
        }
        await websocket.send_text(json.dumps(frame, ensure_ascii=False))

    def clear_session(self, session_id: str) -> None:
        """Clear buffers and counters for a session (useful in tests/cleanup)."""
        self._buffers.pop(session_id, None)
        self._counters.pop(session_id, None)
        self._connections.pop(session_id, None)

    @property
    def heartbeat_interval(self) -> float:
        return self._heartbeat_interval


# Singleton manager instance
ws_manager = WebSocketManager()


async def _handle_session_websocket(
    websocket: WebSocket,
    session_id: str,
    last_event_id: int = 0,
) -> None:
    """Shared handler for /ws/{session_id} and legacy /ws/research/{session_id}."""
    from app.services.session_runner import SessionNotFoundError, session_runner

    try:
        await session_runner.aget_status(session_id)
    except SessionNotFoundError:
        logger.warning("WebSocket rejected for unknown session=%s", session_id)
        await websocket.accept()
        await websocket.close(code=4404, reason="Session not found")
        return

    await ws_manager.connect(session_id, websocket, last_event_id=last_event_id)

    async def _heartbeat_loop() -> None:
        while True:
            await asyncio.sleep(ws_manager.heartbeat_interval)
            await ws_manager.send_heartbeat(session_id, websocket)

    hb_task = asyncio.create_task(_heartbeat_loop())
    try:
        while True:
            raw_text = await websocket.receive_text()
            try:
                msg = json.loads(raw_text)
            except json.JSONDecodeError:
                continue

            if isinstance(msg, dict) and msg.get("type") == "PING":
                await ws_manager.send_heartbeat(session_id, websocket)
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected: session=%s", session_id)
    except Exception as exc:
        logger.warning("WebSocket error for session=%s: %s", session_id, exc)
    finally:
        hb_task.cancel()
        ws_manager.disconnect(session_id, websocket)


@router.websocket("/ws/{session_id}")
async def session_websocket(
    websocket: WebSocket,
    session_id: str,
    last_event_id: int = Query(default=0, ge=0),
) -> None:
    """Primary WebSocket endpoint per docs/spec/02_data_and_api.md."""
    await _handle_session_websocket(websocket, session_id, last_event_id=last_event_id)


@router.websocket("/ws/research/{session_id}")
async def research_websocket_legacy(
    websocket: WebSocket,
    session_id: str,
    last_event_id: int = Query(default=0, ge=0),
) -> None:
    """Backward-compatible alias for legacy frontend WebSocket URL."""
    await _handle_session_websocket(websocket, session_id, last_event_id=last_event_id)


async def broadcast_to_session(
    session_id: str,
    event_type: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Convenience wrapper to emit an event to a session."""
    return await ws_manager.emit(session_id, event_type, payload)
