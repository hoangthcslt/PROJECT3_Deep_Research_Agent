"""
Offline Golden-Run Replay Service (W7-4).

Loads recorded real benchmark runs (`TC01`, `TC02`, `TC10`) from
`backend/tests/fixtures/golden_runs/` and provides deterministic offline doubles
for LLM, Search, Reader, Extractor, and Knowledge Graph so the full web UI
(3 HITL checkpoints, WebSocket progress, Markdown/PDF/BibTeX export, Knowledge Graph)
works smoothly even with network disabled or API quota exhausted during defense demos.
"""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

from app.models.schemas import (
    AuthorInfo,
    ExtractedFinding,
    ExtractedKnowledge,
    PaperSearchResult,
    WebScrapeResult,
    WebSearchResult,
)
from app.prompts.planner_v1 import PlannedSubQuestion, PlannerResult
from app.prompts.reflector_v1 import ReflectorResult, SubQuestionEvaluation
from app.services.llm_service import LLMResult

DEFAULT_GOLDEN_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "golden_runs"


class GoldenReplayStore:
    """Loads and matches recorded golden benchmark runs for offline defense demos."""

    def __init__(self, golden_dir: Path | None = None) -> None:
        self._dir = golden_dir or DEFAULT_GOLDEN_DIR
        self._runs: dict[str, dict[str, Any]] = {}
        self._active_tc_id: str = "TC01"
        self.reload()

    def reload(self) -> None:
        self._runs.clear()
        if not self._dir.exists():
            return
        for path in sorted(self._dir.glob("*_golden.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            tc_id = str(data.get("tc_id") or path.stem.split("_")[0]).upper()
            self._runs[tc_id] = data
        if "TC01" in self._runs:
            self._active_tc_id = "TC01"
        elif self._runs:
            self._active_tc_id = next(iter(self._runs))

    @property
    def available_cases(self) -> list[dict[str, Any]]:
        """List summary metadata for all loaded offline golden scenarios."""
        return [
            {
                "tc_id": tc_id,
                "category": rec.get("category", ""),
                "query": rec.get("query", ""),
                "sources_count": rec.get("sources_count", len(rec.get("sources") or [])),
                "report_chars": len(str(rec.get("report") or "")),
            }
            for tc_id, rec in sorted(self._runs.items())
        ]

    def match_query(self, query_text: str, preferred_tc: str | None = None) -> dict[str, Any]:
        """Select the closest recorded golden run for a user query and set it active."""
        if not self._runs:
            raise FileNotFoundError(f"No *_golden.json fixtures found in {self._dir}")

        if preferred_tc and preferred_tc.upper() in self._runs:
            self._active_tc_id = preferred_tc.upper()
            return self._runs[self._active_tc_id]

        q = query_text.lower()
        if "mamba" in q or "quantum" in q or "lượng tử" in q or "tc10" in q:
            target = "TC10"
        elif "attention" in q or "transformer" in q or "vaswani" in q or "tc02" in q:
            target = "TC02"
        elif "langgraph" in q or "crewai" in q or "autogen" in q or "multi-agent" in q or "tc01" in q:
            target = "TC01"
        else:
            # Lexical overlap fallback across all loaded golden queries
            q_tokens = {w for w in re.findall(r"\w+", q) if len(w) > 2}
            best_id = self._active_tc_id
            best_score = -1
            for tc_id, rec in self._runs.items():
                r_tokens = {w for w in re.findall(r"\w+", str(rec.get("query") or "").lower()) if len(w) > 2}
                overlap = len(q_tokens & r_tokens)
                if overlap > best_score:
                    best_score = overlap
                    best_id = tc_id
            target = best_id

        self._active_tc_id = target if target in self._runs else next(iter(self._runs))
        return self._runs[self._active_tc_id]

    @property
    def current(self) -> dict[str, Any]:
        if not self._runs:
            raise FileNotFoundError(f"No *_golden.json fixtures found in {self._dir}")
        return self._runs.get(self._active_tc_id) or next(iter(self._runs.values()))

    def build_graph_payload(self, tc_id: str | None = None) -> dict[str, Any]:
        """Build a Knowledge Graph response (Source, Author, Finding nodes) from recorded golden data."""
        rec = self._runs.get((tc_id or self._active_tc_id).upper()) or self.current
        nodes: list[dict[str, Any]] = []
        links: list[dict[str, Any]] = []
        author_node_ids: dict[str, str] = {}
        source_node_ids: dict[str, str] = {}

        # Limit to top 10 sources + top 8 findings for clean, responsive visual layout
        for idx, src in enumerate((rec.get("sources") or [])[:10], start=1):
            ref_id = str(src.get("source_id") or f"REF_{idx}")
            nid = f"src_{ref_id}"
            source_node_ids[ref_id] = nid
            nodes.append(
                {
                    "id": nid,
                    "label": "Source",
                    "properties": {
                        "ref_id": ref_id,
                        "title": src.get("title") or "Untitled",
                        "year": src.get("year"),
                        "url": src.get("url") or "",
                        "source_type": src.get("source_type") or "webpage",
                    },
                }
            )
            for author in (src.get("authors") or [])[:2]:
                aname = str(author).strip()
                if not aname:
                    continue
                if aname not in author_node_ids:
                    aid = f"auth_{len(author_node_ids) + 1}"
                    author_node_ids[aname] = aid
                    nodes.append(
                        {
                            "id": aid,
                            "label": "Author",
                            "properties": {"name": aname, "author_id": aid},
                        }
                    )
                links.append({"source": author_node_ids[aname], "target": nid, "type": "AUTHORED"})

        for idx, f in enumerate((rec.get("findings_excerpt") or [])[:8], start=1):
            fid = f"find_{idx}"
            nodes.append(
                {
                    "id": fid,
                    "label": "Finding",
                    "properties": {
                        "claim": str(f.get("claim") or "")[:220],
                        "confidence": float(f.get("confidence_score") or 0.9),
                    },
                }
            )
            for sid in f.get("source_ids") or []:
                target = source_node_ids.get(str(sid))
                if target:
                    links.append({"source": fid, "target": target, "type": "EXTRACTED_FROM"})

        return {"enabled": True, "nodes": nodes, "links": links}


class GoldenReplayLLM:
    """Offline LLMService double backed by recorded golden runs (W7-4)."""

    def __init__(
        self,
        store: GoldenReplayStore,
        *,
        delay_scale: float = 0.6,
        pinned_tc: str | None = None,
    ) -> None:
        self._store = store
        self._delay_scale = max(0.0, delay_scale)
        self._pinned_tc = pinned_tc

    async def _sleep(self, seconds: float) -> None:
        delay = seconds * self._delay_scale
        if delay > 0:
            await asyncio.sleep(delay)

    async def generate_structured(
        self,
        prompt: str,
        response_schema: type[Any],
        **kwargs: Any,
    ) -> LLMResult[Any]:
        await self._sleep(0.35)

        if response_schema == PlannerResult:
            # Extract research topic from planner prompt delimiters to pick the matching golden run
            m = re.search(
                r"<<<RESEARCH_TOPIC_START>>>\s*(.*?)\s*<<<RESEARCH_TOPIC_END>>>",
                prompt,
                re.DOTALL,
            )
            topic = m.group(1) if m else prompt
            rec = self._store.match_query(topic, preferred_tc=self._pinned_tc)
            plan_items = list(rec.get("research_plan") or [])
            sub_qs = [
                PlannedSubQuestion(
                    id=str(item.get("id") or f"sq_{i}"),
                    question=str(item.get("question") or ""),
                    target_source=str(item.get("target_source") or "web"),
                    rationale="Recorded golden plan sub-question (offline replay)",
                )
                for i, item in enumerate(plan_items[:5], start=1)
            ]
            while len(sub_qs) < 3:
                idx = len(sub_qs) + 1
                sub_qs.append(
                    PlannedSubQuestion(
                        id=f"sq_{idx}",
                        question=str(rec.get("query") or "IT research survey"),
                        target_source="web",
                        rationale="Recorded fallback query",
                    )
                )
            return LLMResult(
                data=PlannerResult(
                    domain=str(rec.get("category") or "Computer Science"),
                    constraints=["Offline Golden Replay (W7-4)"],
                    sub_questions=sub_qs[:5],
                ),
                input_tokens=620,
                output_tokens=290,
                total_tokens=910,
                model="golden-replay-offline",
            )

        if response_schema == ReflectorResult:
            rec = self._store.current
            scores = dict(rec.get("sub_question_scores") or {})
            plan_items = list(rec.get("research_plan") or [])
            evals: list[SubQuestionEvaluation] = []
            for item in plan_items:
                sq_id = str(item.get("id") or "sq_1")
                # Force >= 0.80 in offline replay so single-loop replay finishes fast while preserving real data
                score_val = max(0.82, float(scores.get(sq_id, rec.get("coverage_score") or 0.85)))
                evals.append(
                    SubQuestionEvaluation(
                        sub_question_id=sq_id,
                        sub_question_text=str(item.get("question") or ""),
                        coverage_score=min(1.0, round(score_val, 2)),
                        evidence_found=f"Replayed grounded findings from golden run {rec.get('tc_id')}.",
                    )
                )
            return LLMResult(
                data=ReflectorResult(
                    sub_question_evaluations=evals,
                    contradictions=[],
                    overall_assessment=(
                        f"Chế độ Demo Dự phòng Offline ({rec.get('tc_id')}): "
                        "Đã nạp đầy đủ bằng chứng đã kiểm chứng từ phiên ghi thực nghiệm."
                    ),
                    recommended_gaps=[],
                ),
                input_tokens=1100,
                output_tokens=340,
                total_tokens=1440,
                model="golden-replay-offline",
            )

        raise ValueError(f"Unsupported structured schema in golden replay: {response_schema}")

    async def generate_text(self, prompt: str, **kwargs: Any) -> LLMResult[str]:
        await self._sleep(0.45)
        rec = self._store.current
        report_md = str(rec.get("report") or "# Báo cáo mẫu Offline\n")

        if "[HITL 3 REWRITE INSTRUCTIONS]" in prompt:
            prior_nums = [int(n) for n in re.findall(r"Bản hiệu chỉnh #(\d+)", prompt)]
            rev_num = max(prior_nums, default=0) + 1
            fb_delim = re.search(
                r"<<<REVIEWER_FEEDBACK_START>>>\s*(.*?)\s*<<<REVIEWER_FEEDBACK_END>>>",
                prompt,
                flags=re.DOTALL,
            )
            fb_match = re.search(r"Reviewer Feedback:\s*(.+)", prompt)
            sec_match = re.search(r"requested revisions for\s*(.+)\.", prompt)
            feedback_text = (
                fb_delim.group(1).strip()
                if fb_delim
                else (fb_match.group(1).strip() if fb_match else "Đã điều chỉnh theo yêu cầu.")
            )
            sections_text = sec_match.group(1).strip() if sec_match else "toàn bộ báo cáo"
            sources = list(rec.get("sources") or [])
            first_ref = str(sources[0].get("source_id") if sources else "REF_1")
            banner = (
                f"> **Bản hiệu chỉnh #{rev_num}** ({sections_text}): "
                f"Đã cập nhật phân tích theo phản hồi \"{feedback_text}\" dựa trên bằng chứng [^{first_ref}].\n\n"
            )
            if "[HITL 3 SURGICAL SECTION REWRITE]" in prompt:
                target_match = re.search(
                    r"<<<TARGET_SECTIONS_START>>>\s*(.*?)\s*<<<TARGET_SECTIONS_END>>>",
                    prompt,
                    flags=re.DOTALL,
                )
                if target_match:
                    target_md = target_match.group(1).strip()
                    t_lines = target_md.splitlines()
                    if t_lines and t_lines[0].startswith("## "):
                        report_md = t_lines[0] + "\n\n" + banner + "\n".join(t_lines[1:]).lstrip()
                    else:
                        report_md = banner + target_md
                else:
                    report_md = banner + report_md
            else:
                lines = report_md.splitlines()
                if lines and lines[0].startswith("#"):
                    report_md = lines[0] + "\n\n" + banner + "\n".join(lines[1:]).lstrip()
                else:
                    report_md = banner + report_md

        in_tok = int(rec.get("input_tokens") or 2400)
        out_tok = int(rec.get("output_tokens") or 1200)
        return LLMResult(
            data=report_md,
            input_tokens=in_tok,
            output_tokens=out_tok,
            total_tokens=in_tok + out_tok,
            model="golden-replay-offline",
        )


def build_golden_tool_doubles(
    store: GoldenReplayStore,
    *,
    delay_scale: float = 0.6,
) -> dict[str, Any]:
    """Create offline async doubles for search_papers, search_web, read_url, qdrant, and extractor."""
    scale = max(0.0, delay_scale)

    async def fake_papers(query: str, **kwargs: Any) -> list[PaperSearchResult]:
        if scale > 0:
            await asyncio.sleep(0.15 * scale)
        rec = store.current
        out: list[PaperSearchResult] = []
        for idx, s in enumerate(rec.get("sources") or [], start=1):
            if s.get("source_type") != "paper":
                continue
            authors = [str(a) for a in (s.get("authors") or [])]
            out.append(
                PaperSearchResult(
                    paper_id=f"golden_{rec.get('tc_id')}_{idx}",
                    title=str(s.get("title") or "Untitled Paper"),
                    abstract=str(s.get("content_snippet") or "Recorded abstract."),
                    authors=authors,
                    author_details=[AuthorInfo(name=a) for a in authors],
                    citation_count=int(s.get("citation_count") or 0),
                    year=s.get("year"),
                    doi=s.get("doi"),
                    url=str(s.get("url") or f"https://www.semanticscholar.org/paper/golden-{idx}"),
                )
            )
        return out[:6]

    async def fake_web(query: str, **kwargs: Any) -> list[WebSearchResult]:
        if scale > 0:
            await asyncio.sleep(0.15 * scale)
        rec = store.current
        out: list[WebSearchResult] = []
        for s in rec.get("sources") or []:
            if s.get("source_type") == "paper":
                continue
            out.append(
                WebSearchResult(
                    title=str(s.get("title") or "Web Reference"),
                    url=str(s.get("url") or "https://example.org/golden"),
                    content_snippet=str(s.get("content_snippet") or "Recorded web content."),
                    relevance_score=0.92,
                )
            )
        return out[:6]

    async def fake_read_url(url: str) -> WebScrapeResult:
        rec = store.current
        for doc in rec.get("documents_excerpt") or []:
            if doc.get("url") == url:
                return WebScrapeResult(
                    url=url,
                    title=str(doc.get("title") or "Recorded Document"),
                    full_text=str(doc.get("content") or ""),
                    extracted_date="2026-12-04",
                )
        for src in rec.get("sources") or []:
            if src.get("url") == url:
                return WebScrapeResult(
                    url=url,
                    title=str(src.get("title") or "Recorded Source"),
                    full_text=str(src.get("content_snippet") or ""),
                    extracted_date="2026-12-04",
                )
        return WebScrapeResult(
            url=url,
            title="Recorded Reference",
            full_text="Recorded evidence content from golden run.",
            extracted_date="2026-12-04",
        )

    async def fake_qdrant_search(session_id: str, query_text: str, top_k: int = 5) -> list[dict[str, Any]]:
        rec = store.current
        chunks: list[dict[str, Any]] = []
        for doc in (rec.get("documents_excerpt") or [])[:top_k]:
            chunks.append(
                {
                    "source_id": str(doc.get("source_id") or "REF_1"),
                    "content": str(doc.get("content") or "")[:1500],
                    "text": str(doc.get("content") or "")[:1500],
                    "title": str(doc.get("title") or ""),
                }
            )
        return chunks

    async def fake_extract(**kwargs: Any) -> ExtractedKnowledge:
        rec = store.current
        findings = [
            ExtractedFinding(
                claim=str(f.get("claim") or ""),
                evidence=str(f.get("evidence") or ""),
                source_ids=[str(sid) for sid in (f.get("source_ids") or ["REF_1"])],
                confidence_score=float(f.get("confidence_score") or 0.9),
            )
            for f in (rec.get("findings_excerpt") or [])[:12]
            if f.get("claim") and f.get("evidence")
        ]
        return ExtractedKnowledge(findings=findings, entities=[])

    return {
        "search_papers": fake_papers,
        "search_web": fake_web,
        "read_url": fake_read_url,
        "qdrant_search": fake_qdrant_search,
        "extract": fake_extract,
    }
