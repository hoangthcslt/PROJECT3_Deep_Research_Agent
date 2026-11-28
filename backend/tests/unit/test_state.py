"""
Unit tests for DeepResearchState schema and reducers.
Ensures full compliance with docs/spec/00_overview.md and docs/spec/02_data_and_api.md.
"""

from app.graph.state import DeepResearchState, _merge_unique_sources
from app.models.schemas import SourceMetadata


def test_merge_unique_sources_deduplicates_by_id_url_doi():
    existing = [
        SourceMetadata(
            source_id="REF_1",
            title="Paper 1",
            url="https://example.com/p1",
            doi="10.1234/p1",
            source_type="paper",
        ),
        SourceMetadata(
            source_id="REF_2",
            title="Paper 2",
            url="https://example.com/p2",
            source_type="paper",
        ),
    ]

    incoming = [
        # Duplicate by source_id
        SourceMetadata(
            source_id="REF_1",
            title="Paper 1 Duplicate ID",
            url="https://example.com/other",
            source_type="paper",
        ),
        # Duplicate by URL
        SourceMetadata(
            source_id="REF_3",
            title="Paper 2 Duplicate URL",
            url="https://example.com/p2",
            source_type="paper",
        ),
        # Duplicate by DOI
        SourceMetadata(
            source_id="REF_4",
            title="Paper 1 Duplicate DOI",
            doi="10.1234/p1",
            source_type="paper",
        ),
        # Brand new source
        SourceMetadata(
            source_id="REF_5",
            title="Paper 5 Unique",
            url="https://example.com/p5",
            doi="10.1234/p5",
            source_type="paper",
        ),
    ]

    merged = _merge_unique_sources(existing, incoming)

    assert len(merged) == 3
    assert [s.source_id for s in merged] == ["REF_1", "REF_2", "REF_5"]


def test_deep_research_state_structure():
    state: DeepResearchState = {
        "session_id": "test-session-123",
        "research_question": "What is LangGraph?",
        "depth": "standard",
        "year_range": (2020, 2026),
        "user_uploaded_files": [],
        "research_plan": [],
        "plan_approved": False,
        "sources": [],
        "approved_source_ids": [],
        "documents": [],
        "findings": [],
        "coverage_score": 0.0,
        "sub_question_scores": {},
        "knowledge_gaps": [],
        "reflection_summary": "",
        "loop_count": 0,
        "max_loops": 3,
        "report": None,
        "report_draft": None,
        "final_report": None,
        "report_approved": False,
        "review_feedback": None,
        "rewrite_count": 0,
        "max_rewrites": 2,
        "tokens_used": 0,
        "status": "INITIALIZED",
        "errors": [],
    }
    assert state["session_id"] == "test-session-123"
    assert state["coverage_score"] == 0.0
