"""
Unit tests for SQLAlchemy models and database schema contracts (W3-2).
Runs in unit test suite with SQLite in-memory (no external network / database dependency).
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.enums import SessionStatus
from app.db.models import (
    FinalReport,
    ResearchSession,
    Source,
    SourceFeedback,
    User,
    UserPreference,
)


@pytest.fixture
def in_memory_db() -> Session:
    """Provide a clean in-memory SQLite database for testing model schema & relationships."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)


def test_session_status_enum_has_all_13_states() -> None:
    expected = {
        "INITIALIZED",
        "PLANNING",
        "WAITING_PLAN_APPROVAL",
        "SEARCHING",
        "WAITING_SOURCE_CURATION",
        "READING",
        "EXTRACTING",
        "REFLECTING",
        "SYNTHESIZING",
        "WAITING_REPORT_APPROVAL",
        "COMPLETED",
        "FAILED",
        "CANCELLED",
    }
    actual = {s.value for s in SessionStatus}
    assert actual == expected


def test_user_and_preferences_relationship(in_memory_db: Session) -> None:
    user = User(email="researcher@example.com", full_name="Hoang Nguyen")
    in_memory_db.add(user)
    in_memory_db.commit()

    pref = UserPreference(
        user_id=user.user_id,
        negative_domains=["spam-journal.org"],
        disliked_patterns=["crypto"],
        preferred_types=["paper"],
        min_citation_count=10,
    )
    in_memory_db.add(pref)
    in_memory_db.commit()

    fetched_user = in_memory_db.scalar(select(User).where(User.email == "researcher@example.com"))
    assert fetched_user is not None
    assert len(fetched_user.preferences) == 1
    assert fetched_user.preferences[0].negative_domains == ["spam-journal.org"]
    assert fetched_user.preferences[0].min_citation_count == 10


def test_research_session_with_sources_and_report(in_memory_db: Session) -> None:
    session_obj = ResearchSession(
        user_query="How does DeepSeek-V3 compare with Llama 3?",
        depth_level="deep",
        year_from=2024,
        year_to=2026,
        status=SessionStatus.INITIALIZED,
        loop_count=0,
        rewrite_count=0,
        tokens_used=1200,
    )
    in_memory_db.add(session_obj)
    in_memory_db.commit()

    source = Source(
        session_id=session_obj.session_id,
        ref_id="REF_1",
        title="DeepSeek-V3 Technical Report",
        url="https://arxiv.org/abs/2412.19437",
        doi="10.48550/arXiv.2412.19437",
        year=2024,
        citation_count=120,
        tier=1,
        source_type="paper",
        approved=True,
    )
    in_memory_db.add(source)

    report = FinalReport(
        session_id=session_obj.session_id,
        markdown_content="# Report\nDeepSeek-V3 outperforms baseline [^REF_1].",
        citations_json=[{"ref_id": "REF_1", "title": "DeepSeek-V3 Technical Report"}],
        evaluation_scores={"faithfulness": 0.98},
    )
    in_memory_db.add(report)
    in_memory_db.commit()

    reloaded = in_memory_db.scalar(
        select(ResearchSession).where(ResearchSession.session_id == session_obj.session_id)
    )
    assert reloaded is not None
    assert len(reloaded.sources) == 1
    assert reloaded.sources[0].ref_id == "REF_1"
    assert reloaded.sources[0].tier == 1
    assert reloaded.report is not None
    assert "REF_1" in reloaded.report.markdown_content


def test_source_feedback_cascade_delete(in_memory_db: Session) -> None:
    session_obj = ResearchSession(user_query="Qdrant vs Milvus")
    in_memory_db.add(session_obj)
    in_memory_db.commit()

    source = Source(
        session_id=session_obj.session_id,
        ref_id="REF_2",
        title="Medium blog on Vector DB",
        url="https://medium.com/fake",
        source_type="webpage",
    )
    in_memory_db.add(source)
    in_memory_db.commit()

    feedback = SourceFeedback(
        source_id=source.source_id,
        reason="Low credibility blog post",
        rule_json={"action": "downrank", "domain": "medium.com"},
    )
    in_memory_db.add(feedback)
    in_memory_db.commit()

    # Deleting the source should cascade delete feedback
    in_memory_db.delete(source)
    in_memory_db.commit()

    remaining_feedback = in_memory_db.scalars(select(SourceFeedback)).all()
    assert len(remaining_feedback) == 0
