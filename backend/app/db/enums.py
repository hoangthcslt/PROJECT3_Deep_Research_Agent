"""
Database enumeration types.
"""

from __future__ import annotations

import enum


class SessionStatus(enum.StrEnum):
    """
    13 session statuses specified in docs/spec/00_overview.md & 02_data_and_api.md.
    """

    INITIALIZED = "INITIALIZED"
    PLANNING = "PLANNING"
    WAITING_PLAN_APPROVAL = "WAITING_PLAN_APPROVAL"
    SEARCHING = "SEARCHING"
    WAITING_SOURCE_CURATION = "WAITING_SOURCE_CURATION"
    READING = "READING"
    EXTRACTING = "EXTRACTING"
    REFLECTING = "REFLECTING"
    SYNTHESIZING = "SYNTHESIZING"
    WAITING_REPORT_APPROVAL = "WAITING_REPORT_APPROVAL"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
