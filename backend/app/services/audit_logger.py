"""
Structured Audit Logging for Mowsis Deep Research Agent (W4-10).
Outputs structured JSON log records tracking session_id, node name, token consumption,
latency, and pipeline events.

Spec compliance:
- docs/plan.md (W4-10)
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

logger = logging.getLogger("mowsis.audit")


class AuditLogRecord:
    """Helper to record and serialize structured lifecycle events."""

    def __init__(self, session_id: str, node: str) -> None:
        self.session_id = session_id
        self.node = node
        self.start_time = time.perf_counter()

    def log_completion(
        self,
        event: str,
        tokens_used: int = 0,
        status: str = "SUCCESS",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        duration_ms = round((time.perf_counter() - self.start_time) * 1000, 2)
        record = {
            "timestamp": time.time(),
            "session_id": self.session_id,
            "node": self.node,
            "event": event,
            "status": status,
            "latency_ms": duration_ms,
            "tokens_used": tokens_used,
            "metadata": metadata or {},
        }
        logger.info(json.dumps(record, ensure_ascii=False))
        return record
