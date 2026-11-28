"""
Unit tests for structured audit logger (W4-10).
"""

from app.services.audit_logger import AuditLogRecord


def test_audit_log_record():
    tracker = AuditLogRecord(session_id="session-123", node="planner")
    record = tracker.log_completion(
        event="NODE_COMPLETED",
        tokens_used=250,
        status="SUCCESS",
        metadata={"sub_questions_count": 4},
    )

    assert record["session_id"] == "session-123"
    assert record["node"] == "planner"
    assert record["tokens_used"] == 250
    assert record["latency_ms"] >= 0.0
    assert record["metadata"]["sub_questions_count"] == 4
