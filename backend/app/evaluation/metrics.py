"""
Quantitative Metrics, Statistical Aggregation, and Human-Judge Calibration (W6-1, W6-2, W6-6).

All functions here are pure and deterministic so they can be unit-tested offline.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter
from typing import Any
from urllib.parse import urlparse


def compute_source_diversity(sources: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Compute Source Diversity Index (SDI) metrics from a run's sources list:
    - breakdown by source_type (`paper`, `webpage`, `uploaded_pdf`)
    - unique domain count
    - max single-domain share (Evaluation Strategy penalizes >= 0.80 from 1 domain)
    """
    if not sources:
        return {
            "total_sources": 0,
            "by_type": {},
            "unique_domains": 0,
            "max_domain_share": 0.0,
            "passes_diversity_rule": True,
        }

    type_counts: Counter[str] = Counter()
    domain_counts: Counter[str] = Counter()

    for src in sources:
        stype = str(src.get("source_type") or "unknown")
        type_counts[stype] += 1
        url = src.get("url") or ""
        if url:
            host = (urlparse(str(url)).hostname or "").lower().removeprefix("www.")
            if host:
                domain_counts[host] += 1
        elif stype == "uploaded_pdf":
            domain_counts["local_uploaded_pdf"] += 1

    total_with_domain = sum(domain_counts.values())
    max_share = (
        round(max(domain_counts.values()) / total_with_domain, 4)
        if total_with_domain > 0
        else 0.0
    )

    return {
        "total_sources": len(sources),
        "by_type": dict(type_counts),
        "unique_domains": len(domain_counts),
        "max_domain_share": max_share,
        "passes_diversity_rule": not (total_with_domain >= 2 and max_share >= 0.80),
    }


def _percentile(sorted_vals: list[float], pct: float) -> float:
    """Linear-interpolated percentile on a non-empty sorted list (pct in 0..100)."""
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(sorted_vals[int(k)])
    return float(sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f))


def summarize_numeric(values: list[float]) -> dict[str, float | int]:
    """Return count, mean, std, min, p50, p95, max for a numeric series."""
    if not values:
        return {
            "count": 0,
            "mean": 0.0,
            "std": 0.0,
            "min": 0.0,
            "p50": 0.0,
            "p95": 0.0,
            "max": 0.0,
        }
    ordered = sorted(float(v) for v in values)
    mean_v = statistics.fmean(ordered)
    std_v = statistics.stdev(ordered) if len(ordered) >= 2 else 0.0
    return {
        "count": len(ordered),
        "mean": round(mean_v, 4),
        "std": round(std_v, 4),
        "min": round(ordered[0], 4),
        "p50": round(_percentile(ordered, 50.0), 4),
        "p95": round(_percentile(ordered, 95.0), 4),
        "max": round(ordered[-1], 4),
    }


def aggregate_benchmark_runs(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Aggregate completed benchmark run records overall and grouped by `tc_id`.
    Computes mean +/- std across repeated runs for all Spec 00 & Plan W6-1/W6-6 metrics.
    """
    completed = [r for r in runs if r.get("status") == "COMPLETED"]
    failed = [r for r in runs if r.get("status") != "COMPLETED"]

    def _collect(subset: list[dict[str, Any]]) -> dict[str, Any]:
        latencies: list[float] = []
        tokens: list[float] = []
        costs: list[float] = []
        loops: list[float] = []
        coverages: list[float] = []
        citation_validities: list[float] = []
        faithfulness_scores: list[float] = []
        srr_scores: list[float] = []
        coherence_scores: list[float] = []
        completeness_scores: list[float] = []
        plan_scores: list[float] = []
        tc10_abstentions: list[float] = []

        for run in subset:
            if run.get("latency_seconds") is not None:
                latencies.append(float(run["latency_seconds"]))
            if run.get("tokens_used") is not None:
                tokens.append(float(run["tokens_used"]))
            if run.get("estimated_cost_usd") is not None:
                costs.append(float(run["estimated_cost_usd"]))
            if run.get("loop_count") is not None:
                loops.append(float(run["loop_count"]))
            if run.get("coverage_score") is not None:
                coverages.append(float(run["coverage_score"]))

            audit = run.get("citation_audit") or {}
            if audit.get("citation_validity_rate") is not None:
                citation_validities.append(float(audit["citation_validity_rate"]))

            judge = run.get("judge") or {}
            if judge.get("faithfulness_score") is not None:
                faithfulness_scores.append(float(judge["faithfulness_score"]))
            if judge.get("srr") is not None:
                srr_scores.append(float(judge["srr"]))
            if judge.get("coherence_score") is not None:
                coherence_scores.append(float(judge["coherence_score"]))
            if judge.get("completeness_score") is not None:
                completeness_scores.append(float(judge["completeness_score"]))
            if judge.get("plan_quality_score") is not None:
                plan_scores.append(float(judge["plan_quality_score"]))
            if run.get("is_adversarial_zero_data") and judge.get("proper_abstention") is not None:
                tc10_abstentions.append(1.0 if judge["proper_abstention"] else 0.0)

        return {
            "runs_count": len(subset),
            "latency_seconds": summarize_numeric(latencies),
            "tokens_used": summarize_numeric(tokens),
            "estimated_cost_usd": summarize_numeric(costs),
            "anl_loops": summarize_numeric(loops),
            "coverage_score": summarize_numeric(coverages),
            "citation_validity_rate": summarize_numeric(citation_validities),
            "faithfulness_score": summarize_numeric(faithfulness_scores),
            "srr": summarize_numeric(srr_scores),
            "coherence_score": summarize_numeric(coherence_scores),
            "completeness_score": summarize_numeric(completeness_scores),
            "plan_quality_score": summarize_numeric(plan_scores),
            "adversarial_refusal_rate": summarize_numeric(tc10_abstentions),
        }

    by_tc_grouped: dict[str, list[dict[str, Any]]] = {}
    for run in completed:
        tc_id = str(run.get("tc_id") or "UNKNOWN")
        by_tc_grouped.setdefault(tc_id, []).append(run)

    per_tc = {
        tc_id: _collect(tc_runs)
        for tc_id, tc_runs in sorted(by_tc_grouped.items())
    }

    overall = _collect(completed)

    # NFR targets from docs/spec/00_overview.md (for reporting comparison, NOT asserted as achieved)
    nfr_comparison = {
        "faithfulness_target": 0.95,
        "faithfulness_measured_mean": overall["faithfulness_score"]["mean"],
        "citation_validity_target": 1.0,
        "citation_validity_measured_mean": overall["citation_validity_rate"]["mean"],
        "srr_target": 0.85,
        "srr_measured_mean": overall["srr"]["mean"],
        "anl_target_range": [1.8, 2.5],
        "anl_measured_mean": overall["anl_loops"]["mean"],
        "latency_target_seconds_range": [180.0, 300.0],
        "latency_measured_p50_seconds": overall["latency_seconds"]["p50"],
        "latency_measured_p95_seconds": overall["latency_seconds"]["p95"],
        "cost_target_usd_max": 0.10,
        "cost_measured_mean_usd": overall["estimated_cost_usd"]["mean"],
        "tokens_target_max": 150_000,
        "tokens_measured_p95": overall["tokens_used"]["p95"],
    }

    return {
        "total_runs_recorded": len(runs),
        "completed_runs": len(completed),
        "failed_runs": len(failed),
        "overall": overall,
        "per_tc": per_tc,
        "nfr_comparison": nfr_comparison,
    }


def compute_human_judge_agreement(
    pairs: list[tuple[int, int]],
) -> dict[str, Any]:
    """
    Compute inter-annotator agreement between binary human ground-truth labels
    and LLM-as-a-Judge labels (1 = supported, 0 = hallucinated/unsupported).

    Each tuple in `pairs` is `(human_label, judge_label)`.
    Returns raw agreement rate, Cohen's kappa, confusion matrix, precision/recall/F1.
    """
    if not pairs:
        return {
            "n_items": 0,
            "raw_agreement": 0.0,
            "cohens_kappa": 0.0,
            "confusion_matrix": {"tp": 0, "fp": 0, "fn": 0, "tn": 0},
            "judge_precision": 0.0,
            "judge_recall": 0.0,
            "judge_f1": 0.0,
        }

    tp = sum(1 for h, j in pairs if h == 1 and j == 1)
    tn = sum(1 for h, j in pairs if h == 0 and j == 0)
    fp = sum(1 for h, j in pairs if h == 0 and j == 1)
    fn = sum(1 for h, j in pairs if h == 1 and j == 0)
    n = len(pairs)

    p_o = (tp + tn) / n
    p_human_pos = (tp + fn) / n
    p_judge_pos = (tp + fp) / n
    p_human_neg = (tn + fp) / n
    p_judge_neg = (tn + fn) / n
    p_e = (p_human_pos * p_judge_pos) + (p_human_neg * p_judge_neg)

    if abs(1.0 - p_e) < 1e-12:
        kappa = 1.0 if abs(p_o - 1.0) < 1e-12 else 0.0
    else:
        kappa = (p_o - p_e) / (1.0 - p_e)

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    return {
        "n_items": n,
        "raw_agreement": round(p_o, 4),
        "cohens_kappa": round(kappa, 4),
        "confusion_matrix": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "judge_precision": round(precision, 4),
        "judge_recall": round(recall, 4),
        "judge_f1": round(f1, 4),
    }
