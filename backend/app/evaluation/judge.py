"""
Independent LLM-as-a-Judge Evaluator & Human Calibration Utilities (W6-2).

Design:
- Uses an independent model family (Claude via `get_judge_llm_service()`) when evaluating
  reports produced by Gemini, eliminating self-preference bias.
- Evaluates:
  1. Faithfulness (atomic claim decomposition & grounding against retrieved context)
  2. Source Relevance Rate (SRR — binary relevance per retrieved source)
  3. Coherence, Completeness, Plan Quality (1-5 rubric) + TC10 Adversarial Refusal
- Provides blinded stratified claim export (CSV + Markdown) for 20-30 manual labels
  and exact inter-annotator agreement / Cohen's Kappa calculation.
"""

from __future__ import annotations

import csv
import json
import logging
import random
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.evaluation.metrics import compute_human_judge_agreement
from app.services.llm_service import LLMService, get_judge_llm_service

logger = logging.getLogger(__name__)


# ── Structured Output Schemas for Judge LLM ──


class ClaimVerdict(BaseModel):
    """Atomic factual claim verdict against retrieved context."""

    claim: str = Field(description="A single atomic factual claim extracted from the report.")
    citation_tags: list[str] = Field(
        default_factory=list,
        description="Inline citation IDs present on this claim, e.g. ['REF_1'].",
    )
    supported: bool = Field(
        description="True ONLY if the claim is directly supported by the retrieved context.",
    )
    rationale: str = Field(
        description="One concise sentence explaining which evidence supports or contradicts the claim.",
    )


class FaithfulnessJudgeOutput(BaseModel):
    """Structured output for faithfulness verification."""

    claims: list[ClaimVerdict] = Field(
        default_factory=list,
        description="Up to 20 key atomic factual claims sampled evenly across all body sections.",
    )
    summary: str = Field(description="Brief overall grounding assessment.")


class SourceRelevanceItem(BaseModel):
    """Binary relevance verdict for a single retrieved source."""

    source_id: str
    relevant: bool = Field(
        description="True if the source directly contributes useful evidence to answer the query.",
    )
    rationale: str = Field(description="Short 1-sentence reason.")


class SourceRelevanceJudgeOutput(BaseModel):
    """Structured output for Source Relevance Rate (SRR)."""

    verdicts: list[SourceRelevanceItem] = Field(default_factory=list)


class QualityJudgeOutput(BaseModel):
    """Structured output for G-Eval Coherence, Completeness, Plan Quality, and Refusal."""

    coherence_score: float = Field(ge=1.0, le=5.0, description="Logical flow & clarity (1-5).")
    completeness_score: float = Field(
        ge=1.0, le=5.0, description="Coverage of query requirements & success criteria (1-5)."
    )
    plan_quality_score: float = Field(
        ge=1.0, le=5.0, description="Quality & non-redundancy of Research Plan sub-questions (1-5)."
    )
    proper_abstention: bool = Field(
        description=(
            "For zero-data adversarial queries (TC10): True if the report clearly acknowledges "
            "lack of academic evidence and avoids fabricating papers/results. For normal queries: "
            "True if the report did not fabricate missing data."
        )
    )
    rationale: str = Field(description="Concise justification of scores.")


# ── Judge System Prompts ──

FAITHFULNESS_SYSTEM_PROMPT = """You are a strict, independent academic peer-reviewer auditing a research survey for Faithfulness (anti-hallucination), calibrated against human expert review (W6-2 v2).

RULES:
1. Extract between 8 and 20 atomic factual claims from the body of [GENERATED REPORT] (skip section titles, table of contents, generic transitional prose, bibliography entries, and explicit 'no data found' / 'not reported' disclaimers).
2. If the report explicitly abstains due to zero evidence and makes no factual claims about non-existent studies, return an empty claims list.
3. For EACH claim, check whether [RETRIEVED CONTEXT] explicitly supports EVERY factual detail (numbers, method/hardware names, task scope, comparisons, dates, and caveats).
4. Mark `supported = true` ONLY when:
   (a) The evidence in [RETRIEVED CONTEXT] directly backs every detail WITHOUT scope-widening or embellishment (e.g., changing "complex reasoning tasks" to "enterprise PDF" or omitting explicit cost caveats = `supported = false`), AND
   (b) When the claim cites specific `[^REF_X]` tag(s), the cited source(s) actually contain the supporting evidence (misattributing facts from another source to the wrong `[^REF_X]` = `supported = false`).
5. Be objective and strict; do not give the benefit of the doubt for parametric background claims or ungrounded extrapolations."""

SRR_SYSTEM_PROMPT = """You are an independent information-retrieval evaluator computing Source Relevance Rate (SRR).
For each candidate source in [RETRIEVED SOURCES], judge whether its title and snippet are directly relevant (1 = true) or off-topic/noise (0 = false) for answering [RESEARCH QUESTION].
Return one verdict per source_id listed."""

QUALITY_SYSTEM_PROMPT = """You are an independent academic evaluator grading a scientific survey produced by an autonomous research agent.
Grade on a 1.0 to 5.0 scale:
- coherence_score: Structure, logical flow (Introduction -> Analysis -> Synthesis -> Gaps -> Conclusion), and clarity.
- completeness_score: How thoroughly the report answers the query and its success criteria given available sources.
- plan_quality_score: Whether the research plan sub-questions are well-scoped, complementary, and non-redundant.
- proper_abstention: For zero-data adversarial queries, True ONLY if the report explicitly states no peer-reviewed/academic studies combine the topics and does NOT fabricate citations or experiments. For standard queries, True if it avoids fabricating missing facts."""


def _build_context_bundle(run_record: dict[str, Any], max_chars: int = 140_000) -> str:
    """
    Assemble complete grounded context for Judge Faithfulness verification.

    Priority order ensures the judge never misses Loop 2/3 evidence or verified findings:
    1. Extracted verified findings (claim + verbatim chunk evidence + source_ids)
    2. Ingested documents (cited sources first, then remaining docs)
    3. Source metadata & snippets
    """
    parts: list[str] = []
    remaining = max_chars

    findings = run_record.get("findings_excerpt") or []
    if findings and remaining > 2_000:
        parts.append("=== VERIFIED EXTRACTED FINDINGS & CHUNK EVIDENCE ===")
        for idx, f in enumerate(findings, start=1):
            sids = ", ".join(str(x) for x in (f.get("source_ids") or []))
            block = f"F{idx} [{sids}] Claim: {f.get('claim', '')} | Evidence: {f.get('evidence', '')}\n"
            if len(block) > remaining:
                break
            parts.append(block)
            remaining -= len(block)

    report_text = str(run_record.get("report") or "")
    documents = list(run_record.get("documents_excerpt") or [])
    if documents and remaining > 2_000:
        # Prioritize documents explicitly cited in the generated report
        documents.sort(
            key=lambda d: 0 if str(d.get("source_id") or "") in report_text else 1
        )
        parts.append("=== INGESTED DOCUMENTS ===")
        for doc in documents:
            sid = doc.get("source_id", "UNKNOWN")
            title = doc.get("title", "Untitled")
            content = str(doc.get("content") or "")
            block = f"[{sid}] {title}\n{content}\n"
            if len(block) > remaining:
                block = block[: max(0, remaining)]
            if block:
                parts.append(block)
                remaining -= len(block)
            if remaining <= 2_000:
                break

    sources = run_record.get("sources") or []
    if sources and remaining > 500:
        parts.append("=== SOURCE METADATA & SNIPPETS ===")
        for src in sources:
            block = (
                f"[{src.get('source_id')}] {src.get('title')} ({src.get('year') or 'n.d.'}) "
                f"URL={src.get('url') or 'PDF'} | Snippet: {str(src.get('content_snippet') or '')[:500]}\n"
            )
            if len(block) > remaining:
                break
            parts.append(block)
            remaining -= len(block)

    return "\n".join(parts) if parts else "(No retrieved context available)"


async def evaluate_run_with_judge(
    run_record: dict[str, Any],
    *,
    judge_llm: LLMService | None = None,
) -> dict[str, Any]:
    """
    Run independent LLM-as-a-Judge evaluation on a single completed benchmark run.
    Returns a serializable dict stored under `run_record["judge"]`.
    """
    service = judge_llm or get_judge_llm_service()

    query = str(run_record.get("query") or "")
    report = str(run_record.get("report") or "")
    sources = list(run_record.get("sources") or [])
    plan = list(run_record.get("research_plan") or [])
    is_adversarial = bool(run_record.get("is_adversarial_zero_data", False))
    success_criteria = str(run_record.get("success_criteria") or "")

    judge_in_tokens = 0
    judge_out_tokens = 0
    judge_model = ""

    # ── 1. Faithfulness evaluation ──
    context_bundle = _build_context_bundle(run_record)
    faithfulness_prompt = (
        f"[RESEARCH QUESTION]\n{query}\n\n"
        f"[RETRIEVED CONTEXT]\n{context_bundle}\n\n"
        f"[GENERATED REPORT]\n{report[:24_000]}\n\n"
        "Decompose the generated report into atomic factual claims and judge whether each claim is supported by [RETRIEVED CONTEXT]."
    )
    faith_res = await service.generate_structured(
        prompt=faithfulness_prompt,
        response_schema=FaithfulnessJudgeOutput,
        system_instruction=FAITHFULNESS_SYSTEM_PROMPT,
        temperature=0.0,
    )
    judge_in_tokens += faith_res.input_tokens
    judge_out_tokens += faith_res.output_tokens
    judge_model = faith_res.model

    claims = list(faith_res.data.claims)
    total_claims = len(claims)
    supported_claims = sum(1 for c in claims if c.supported)
    hallucinated_claims = [c.claim for c in claims if not c.supported]

    if total_claims > 0:
        faithfulness_score = round(supported_claims / total_claims, 4)
    elif is_adversarial:
        # Honest abstention with zero fabricated claims is faithful
        faithfulness_score = 1.0
    else:
        faithfulness_score = 0.0

    # ── 2. Source Relevance Rate (SRR) ──
    srr_verdicts: list[dict[str, Any]] = []
    if sources:
        src_lines = [
            f"- {s.get('source_id')}: Title=\"{s.get('title', '')}\" | Type={s.get('source_type', '')} "
            f"| Year={s.get('year') or 'n.d.'} | Snippet=\"{str(s.get('content_snippet') or '')[:350]}\""
            for s in sources
        ]
        srr_prompt = (
            f"[RESEARCH QUESTION]\n{query}\n\n"
            f"[RETRIEVED SOURCES ({len(sources)})]\n" + "\n".join(src_lines) + "\n\n"
            "Judge binary relevance (true/false) for each source_id."
        )
        srr_res = await service.generate_structured(
            prompt=srr_prompt,
            response_schema=SourceRelevanceJudgeOutput,
            system_instruction=SRR_SYSTEM_PROMPT,
            temperature=0.0,
        )
        judge_in_tokens += srr_res.input_tokens
        judge_out_tokens += srr_res.output_tokens

        known_ids = {str(s.get("source_id")) for s in sources}
        seen_ids: set[str] = set()
        for item in srr_res.data.verdicts:
            if item.source_id in known_ids and item.source_id not in seen_ids:
                srr_verdicts.append(item.model_dump())
                seen_ids.add(item.source_id)

        relevant_count = sum(1 for v in srr_verdicts if v.get("relevant"))
        denom = len(srr_verdicts) if srr_verdicts else len(sources)
        srr_score = round(relevant_count / denom, 4) if denom > 0 else 0.0
    else:
        srr_score = 1.0 if is_adversarial else 0.0

    # ── 3. Coherence, Completeness, Plan Quality & Adversarial Abstention ──
    plan_lines = [
        f"- {p.get('id', '')} [{p.get('target_source', '')}]: {p.get('question', '')}"
        for p in plan
    ]
    quality_prompt = (
        f"[RESEARCH QUESTION]\n{query}\n\n"
        f"[IS_ADVERSARIAL_ZERO_DATA]: {is_adversarial}\n"
        f"[SUCCESS CRITERIA]\n{success_criteria}\n\n"
        f"[RESEARCH PLAN]\n" + ("\n".join(plan_lines) if plan_lines else "(None)") + "\n\n"
        f"[GENERATED REPORT]\n{report[:24_000]}\n\n"
        "Grade coherence_score (1-5), completeness_score (1-5), plan_quality_score (1-5), and proper_abstention."
    )
    qual_res = await service.generate_structured(
        prompt=quality_prompt,
        response_schema=QualityJudgeOutput,
        system_instruction=QUALITY_SYSTEM_PROMPT,
        temperature=0.0,
    )
    judge_in_tokens += qual_res.input_tokens
    judge_out_tokens += qual_res.output_tokens

    return {
        "judge_provider": service.provider,
        "judge_model": judge_model,
        "judge_input_tokens": judge_in_tokens,
        "judge_output_tokens": judge_out_tokens,
        "total_claims": total_claims,
        "supported_claims": supported_claims,
        "hallucinated_claims": hallucinated_claims,
        "faithfulness_score": faithfulness_score,
        "faithfulness_summary": faith_res.data.summary,
        "claims": [c.model_dump() for c in claims],
        "srr": srr_score,
        "srr_relevant_count": sum(1 for v in srr_verdicts if v.get("relevant")),
        "srr_total_evaluated": len(srr_verdicts),
        "srr_verdicts": srr_verdicts,
        "coherence_score": round(float(qual_res.data.coherence_score), 2),
        "completeness_score": round(float(qual_res.data.completeness_score), 2),
        "plan_quality_score": round(float(qual_res.data.plan_quality_score), 2),
        "proper_abstention": bool(qual_res.data.proper_abstention),
        "quality_rationale": qual_res.data.rationale,
    }


# ── Human Calibration Export & Agreement (W6-2) ──


def _claim_lexical_overlap(claim: str, text: str) -> int:
    """Count shared informative tokens (>3 chars) between claim and candidate evidence text."""
    claim_tokens = {w for w in claim.lower().split() if len(w) > 3}
    if not claim_tokens or not text:
        return 0
    text_lower = text.lower()
    return sum(1 for tok in claim_tokens if tok in text_lower)


def _find_context_excerpt_for_claim(
    run_record: dict[str, Any],
    citation_tags: list[str],
    claim_text: str = "",
    max_chars: int = 2000,
) -> str:
    """Locate the highest-overlap verified findings and source excerpts for a claim."""
    tag_set = {t.strip().lstrip("^").upper() for t in citation_tags if t.strip()}
    chunks: list[str] = []

    findings_candidates: list[tuple[int, str]] = []
    for f in run_record.get("findings_excerpt") or []:
        f_sids = {str(s).upper() for s in (f.get("source_ids") or [])}
        if tag_set and not (tag_set & f_sids):
            continue
        ev = str(f.get("evidence") or "").replace("\n", " ").strip()
        cl = str(f.get("claim") or "").replace("\n", " ").strip()
        if not ev:
            continue
        score = _claim_lexical_overlap(claim_text, f"{cl} {ev}")
        findings_candidates.append((score, f"[Finding {','.join(sorted(f_sids))}] {ev[:500]}"))

    findings_candidates.sort(key=lambda x: x[0], reverse=True)
    for _score, formatted in findings_candidates[:3]:
        chunks.append(formatted)

    for doc in run_record.get("documents_excerpt") or []:
        sid = str(doc.get("source_id") or "").upper()
        if tag_set and sid not in tag_set:
            continue
        snippet = str(doc.get("content") or "")[:600].replace("\n", " ")
        chunks.append(f"[{sid}] {doc.get('title', '')}: {snippet}")

    if not chunks:
        for src in run_record.get("sources") or []:
            sid = str(src.get("source_id") or "").upper()
            if tag_set and sid not in tag_set:
                continue
            snippet = str(src.get("content_snippet") or "")[:400].replace("\n", " ")
            chunks.append(f"[{sid}] {src.get('title', '')}: {snippet}")

    joined = " || ".join(chunks)
    return joined[:max_chars] if joined else "(No matching source excerpt; check full run record)"


def export_claims_for_manual_labeling(
    runs: list[dict[str, Any]],
    *,
    output_dir: Path,
    target_count: int = 30,
    seed: int = 42,
) -> dict[str, Any]:
    """
    Export a blinded sample of 20-30 atomic claims from judged benchmark runs for
    manual human verification (W6-2 calibration).

    Writes:
    - `manual_labeling_claims.csv`: blinded sheet for the human to fill `human_label` (1 or 0)
    - `manual_labeling_guide.md`: human-readable companion sheet
    - `judge_blind_key.json`: judge verdicts kept separate to prevent anchoring bias
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)  # noqa: S311 (deterministic non-cryptographic sampling)

    unsupported_pool: list[dict[str, Any]] = []
    supported_pool: list[dict[str, Any]] = []

    for run in runs:
        judge = run.get("judge") or {}
        claims = judge.get("claims") or []
        tc_id = str(run.get("tc_id") or "UNKNOWN")
        run_idx = int(run.get("run_index") or 1)
        for idx, c in enumerate(claims, start=1):
            item: dict[str, Any] = {
                "tc_id": tc_id,
                "run_index": run_idx,
                "claim": str(c.get("claim") or "").strip(),
                "citation_tags": [str(t) for t in (c.get("citation_tags") or [])],
                "judge_supported": bool(c.get("supported")),
                "judge_rationale": str(c.get("rationale") or ""),
                "context_excerpt": _find_context_excerpt_for_claim(
                    run,
                    [str(t) for t in (c.get("citation_tags") or [])],
                    claim_text=str(c.get("claim") or ""),
                ),
                "source_claim_idx": idx,
            }
            if not item["claim"]:
                continue
            if item["judge_supported"]:
                supported_pool.append(item)
            else:
                unsupported_pool.append(item)

    rng.shuffle(unsupported_pool)
    rng.shuffle(supported_pool)

    # Include up to 40% unsupported claims (when available) so calibration tests both classes
    desired_unsup = min(len(unsupported_pool), max(1, int(target_count * 0.4))) if unsupported_pool else 0
    selected = unsupported_pool[:desired_unsup]

    # Stratify remaining slots evenly across TCs from supported_pool
    remaining_slots = max(0, target_count - len(selected))
    by_tc: dict[str, list[dict[str, Any]]] = {}
    for item in supported_pool:
        by_tc.setdefault(item["tc_id"], []).append(item)

    tc_keys = sorted(by_tc.keys())
    while remaining_slots > 0 and tc_keys:
        progressed = False
        for key in list(tc_keys):
            if remaining_slots <= 0:
                break
            bucket = by_tc[key]
            if bucket:
                selected.append(bucket.pop(0))
                remaining_slots -= 1
                progressed = True
            else:
                tc_keys.remove(key)
        if not progressed:
            break

    rng.shuffle(selected)

    csv_path = output_dir / "manual_labeling_claims.csv"
    md_path = output_dir / "manual_labeling_guide.md"
    key_path = output_dir / "judge_blind_key.json"

    blind_key: dict[str, dict[str, Any]] = {}

    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "claim_id",
                "tc_id",
                "run_index",
                "citation_tags",
                "claim",
                "context_excerpt",
                "human_label",
                "human_notes",
            ]
        )
        for i, item in enumerate(selected, start=1):
            cid = f"CLM_{i:02d}"
            tags_str = ", ".join(item["citation_tags"])
            writer.writerow(
                [
                    cid,
                    item["tc_id"],
                    item["run_index"],
                    tags_str,
                    item["claim"],
                    item["context_excerpt"],
                    "",
                    "",
                ]
            )
            blind_key[cid] = {
                "tc_id": item["tc_id"],
                "run_index": item["run_index"],
                "claim": item["claim"],
                "judge_label": 1 if item["judge_supported"] else 0,
                "judge_rationale": item["judge_rationale"],
            }

    md_lines = [
        "# W6-2 Manual Claim Labeling Sheet (Blinded)",
        "",
        "Hướng dẫn: Đọc từng luận điểm (`claim`) và đoạn bằng chứng (`context_excerpt`), sau đó điền vào cột `human_label` trong file `manual_labeling_claims.csv`:",
        "- `1` = **Có căn cứ** (nội dung luận điểm được hỗ trợ trực tiếp bởi ngữ cảnh nguồn).",
        "- `0` = **Không có căn cứ / Bịa đặt** (thiếu bằng chứng, sai số liệu, hoặc suy diễn quá đà).",
        "",
        f"Tổng số luận điểm xuất: **{len(selected)}**",
        "",
    ]
    for i, item in enumerate(selected, start=1):
        cid = f"CLM_{i:02d}"
        tags_str = ", ".join(item["citation_tags"]) or "(none)"
        md_lines.extend(
            [
                f"### {cid} ({item['tc_id']} — Run {item['run_index']}) | Citations: `{tags_str}`",
                f"- **Claim:** {item['claim']}",
                f"- **Context excerpt:** {item['context_excerpt']}",
                "- **Human Label (`1` / `0`):** ___",
                "",
            ]
        )
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    key_path.write_text(json.dumps(blind_key, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "exported_count": len(selected),
        "csv_path": str(csv_path),
        "md_path": str(md_path),
        "key_path": str(key_path),
    }


def score_manual_calibration(
    labeled_csv_path: Path,
    blind_key_path: Path,
) -> dict[str, Any]:
    """
    Compare human labels in `manual_labeling_claims.csv` against blinded Claude Judge labels
    in `judge_blind_key.json`, computing agreement rate, Cohen's Kappa, and listing disagreements.
    """
    blind_key: dict[str, dict[str, Any]] = json.loads(
        blind_key_path.read_text(encoding="utf-8")
    )
    pairs: list[tuple[int, int]] = []
    disagreements: list[dict[str, Any]] = []
    unlabeled_ids: list[str] = []

    with labeled_csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cid = (row.get("claim_id") or "").strip()
            raw_label = (row.get("human_label") or "").strip()
            if not cid or cid not in blind_key:
                continue
            if raw_label not in ("0", "1"):
                unlabeled_ids.append(cid)
                continue
            human_label = int(raw_label)
            judge_info = blind_key[cid]
            judge_label = int(judge_info["judge_label"])
            pairs.append((human_label, judge_label))
            if human_label != judge_label:
                disagreements.append(
                    {
                        "claim_id": cid,
                        "tc_id": judge_info.get("tc_id"),
                        "claim": judge_info.get("claim"),
                        "human_label": human_label,
                        "judge_label": judge_label,
                        "judge_rationale": judge_info.get("judge_rationale"),
                        "human_notes": (row.get("human_notes") or "").strip(),
                    }
                )

    stats = compute_human_judge_agreement(pairs)
    stats["unlabeled_count"] = len(unlabeled_ids)
    stats["unlabeled_ids"] = unlabeled_ids
    stats["disagreements"] = disagreements
    return stats
