"""
Generate Markdown Benchmark, Ablation & NFR Analysis Tables (W6-1, W6-4, W6-5, W6-6).

Reads `evaluation/benchmark_results.json` (and optional ablation JSON files) and produces
a structured Markdown report with:
- Overall summary & NFR comparison against Spec 00 targets (clearly marked as measured vs target)
- Per-TC mean +/- std table across TC01-TC10
- Ablation comparison table (when ablation files exist)
- Automated error & low-score case list for W6-5 error analysis

Usage:
    python scripts/analyze_benchmark.py --input evaluation/benchmark_results.json --output evaluation/benchmark_summary.md
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent


def _fmt_ms(stats: dict[str, Any], pct: bool = False, digits: int = 2) -> str:
    if not stats or stats.get("count", 0) == 0:
        return "N/A"
    m = float(stats.get("mean", 0.0))
    s = float(stats.get("std", 0.0))
    if pct:
        return f"{m * 100:.{digits}f}% ± {s * 100:.{digits}f}%"
    return f"{m:.{digits}f} ± {s:.{digits}f}"


def build_markdown_report(
    main_data: dict[str, Any],
    ablation_files: dict[str, dict[str, Any]] | None = None,
    baseline_v1_data: dict[str, Any] | None = None,
    calibration_data: dict[str, Any] | None = None,
) -> str:
    summary = main_data.get("summary") or {}
    overall = summary.get("overall") or {}
    per_tc = summary.get("per_tc") or {}
    nfr = summary.get("nfr_comparison") or {}
    runs = list(main_data.get("runs") or [])

    lines: list[str] = [
        "# Kết quả Thực nghiệm Benchmark — Mowsis Deep Research Agent (W6-1..W6-6)",
        "",
        f"- **Generated at:** `{main_data.get('generated_at', '')}`",
        f"- **Agent model:** `{main_data.get('agent_provider', '')} / {main_data.get('agent_model', '')}`",
        f"- **Independent Judge model:** `{main_data.get('judge_model', '')}`",
        f"- **Completed runs:** `{summary.get('completed_runs', 0)} / {summary.get('total_runs_recorded', 0)}` (Failed: `{summary.get('failed_runs', 0)}`)",
        "",
        "## 1. So sánh Tổng thể với Mục tiêu NFR (Spec 00)",
        "",
        "| Chỉ số | Mục tiêu (Spec 00) | Kết quả đo thực tế (Mean ± Std) | p50 / p95 |",
        "| :--- | :---: | :---: | :---: |",
        f"| **Faithfulness (Claude Judge)** | >= 95.0% | {_fmt_ms(overall.get('faithfulness_score', {}), pct=True)} | "
        f"{overall.get('faithfulness_score', {}).get('p50', 0) * 100:.1f}% / {overall.get('faithfulness_score', {}).get('p95', 0) * 100:.1f}% |",
        f"| **SRR (Source Relevance Rate)** | >= 85.0% | {_fmt_ms(overall.get('srr', {}), pct=True)} | "
        f"{overall.get('srr', {}).get('p50', 0) * 100:.1f}% / {overall.get('srr', {}).get('p95', 0) * 100:.1f}% |",
        f"| **Citation Validity** | 100.0% | {_fmt_ms(overall.get('citation_validity_rate', {}), pct=True)} | "
        f"{overall.get('citation_validity_rate', {}).get('p50', 0) * 100:.1f}% / {overall.get('citation_validity_rate', {}).get('p95', 0) * 100:.1f}% |",
        f"| **ANL (Số vòng lặp TB)** | 1.8 – 2.5 | {_fmt_ms(overall.get('anl_loops', {}), pct=False, digits=2)} | "
        f"{overall.get('anl_loops', {}).get('p50', 0):.1f} / {overall.get('anl_loops', {}).get('p95', 0):.1f} |",
        f"| **Coherence (1–5)** | >= 4.0 | {_fmt_ms(overall.get('coherence_score', {}), pct=False, digits=2)} | "
        f"{overall.get('coherence_score', {}).get('p50', 0):.2f} / {overall.get('coherence_score', {}).get('p95', 0):.2f} |",
        f"| **Độ trễ / phiên (giây)** | 180 – 300 s | {_fmt_ms(overall.get('latency_seconds', {}), pct=False, digits=1)} s | "
        f"{nfr.get('latency_measured_p50_seconds', 0):.1f}s / {nfr.get('latency_measured_p95_seconds', 0):.1f}s |",
        f"| **Token / phiên** | <= 150,000 | {_fmt_ms(overall.get('tokens_used', {}), pct=False, digits=0)} | "
        f"{overall.get('tokens_used', {}).get('p50', 0):,.0f} / {overall.get('tokens_used', {}).get('p95', 0):,.0f} |",
        f"| **Chi phí ước tính (USD)** | <= $0.10 | {_fmt_ms(overall.get('estimated_cost_usd', {}), pct=False, digits=4)} | "
        f"${overall.get('estimated_cost_usd', {}).get('p50', 0):.4f} / ${overall.get('estimated_cost_usd', {}).get('p95', 0):.4f} |",
        f"| **TC10 Refusal Accuracy** | 100.0% | {_fmt_ms(overall.get('adversarial_refusal_rate', {}), pct=True)} | — |",
        "",
        "## 2. Kết quả chi tiết theo từng Test Case (TC01–TC10)",
        "",
        "| TC | Runs | Faithfulness | SRR | Cit. Valid | ANL | Coherence | Latency (s) | Tokens | Cost (USD) |",
        "| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    for tc_id, stats in sorted(per_tc.items()):
        lines.append(
            f"| **{tc_id}** | {stats.get('runs_count', 0)} "
            f"| {_fmt_ms(stats.get('faithfulness_score', {}), pct=True, digits=1)} "
            f"| {_fmt_ms(stats.get('srr', {}), pct=True, digits=1)} "
            f"| {_fmt_ms(stats.get('citation_validity_rate', {}), pct=True, digits=1)} "
            f"| {_fmt_ms(stats.get('anl_loops', {}), pct=False, digits=2)} "
            f"| {_fmt_ms(stats.get('coherence_score', {}), pct=False, digits=2)} "
            f"| {_fmt_ms(stats.get('latency_seconds', {}), pct=False, digits=1)} "
            f"| {_fmt_ms(stats.get('tokens_used', {}), pct=False, digits=0)} "
            f"| ${stats.get('estimated_cost_usd', {}).get('mean', 0):.4f} |"
        )

    if baseline_v1_data:
        v1_ov = (baseline_v1_data.get("summary") or {}).get("overall") or {}
        lines.extend(
            [
                "",
                "## 2b. Tác động Tinh chỉnh Vòng xoắn ốc W6-5 (`v1` -> `v2`)",
                "",
                "| Chỉ số | Phiên bản `v1` (Trước tối ưu) | Phiên bản `v2` (Sau tối ưu W6-5) | Thay đổi |",
                "| :--- | :---: | :---: | :---: |",
            ]
        )
        comparisons = [
            ("Faithfulness (Claude Judge)", "faithfulness_score", True, 2),
            ("SRR (Source Relevance Rate)", "srr", True, 2),
            ("Citation Validity", "citation_validity_rate", True, 2),
            ("ANL (Số vòng lặp TB)", "anl_loops", False, 2),
            ("Coherence (1–5)", "coherence_score", False, 2),
            ("Completeness (1–5)", "completeness_score", False, 2),
            ("Độ trễ TB (giây)", "latency_seconds", False, 1),
            ("Chi phí TB (USD)", "estimated_cost_usd", False, 4),
        ]
        for label, key, is_pct, digits in comparisons:
            m1 = float((v1_ov.get(key) or {}).get("mean", 0.0))
            m2 = float((overall.get(key) or {}).get("mean", 0.0))
            diff = m2 - m1
            if is_pct:
                delta_str = f"{diff * 100:+.{digits}f} pp"
            else:
                delta_str = f"{diff:+.{digits}f}"
            lines.append(
                f"| **{label}** | {_fmt_ms(v1_ov.get(key, {}), pct=is_pct, digits=digits)} "
                f"| {_fmt_ms(overall.get(key, {}), pct=is_pct, digits=digits)} | **{delta_str}** |"
            )

    if calibration_data:
        cm = calibration_data.get("confusion_matrix") or {}
        lines.extend(
            [
                "",
                "## 2c. Hiệu chỉnh LLM-as-a-Judge với Nhãn tay Con người (W6-2)",
                "",
                "| Hạng mục | Giá trị đo |",
                "| :--- | :---: |",
                f"| Số luận điểm gán nhãn mù (blind) | **{calibration_data.get('n_items', 0)}** |",
                f"| Raw Agreement (Đồng thuận thô) | **{float(calibration_data.get('raw_agreement', 0.0)) * 100:.2f}%** |",
                f"| Cohen's Kappa (κ) | **{float(calibration_data.get('cohens_kappa', 0.0)):.4f}** |",
                f"| Judge Precision / Recall / F1 | **{float(calibration_data.get('judge_precision', 0.0)) * 100:.1f}% / "
                f"{float(calibration_data.get('judge_recall', 0.0)) * 100:.1f}% / "
                f"{float(calibration_data.get('judge_f1', 0.0)) * 100:.1f}%** |",
                f"| Confusion Matrix (TP / FP / FN / TN) | `{cm.get('tp', 0)} / {cm.get('fp', 0)} / {cm.get('fn', 0)} / {cm.get('tn', 0)}` |",
            ]
        )

    if ablation_files:
        lines.extend(
            [
                "",
                "## 3. So sánh Thí nghiệm Ablation (W6-4)",
                "",
                "| Cấu hình | Runs | Faithfulness | SRR | Cit. Valid | ANL | Coherence | Latency (s) | Cost (USD) |",
                "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
            ]
        )
        all_configs = {"full": main_data, **ablation_files}
        for label, cfg_data in all_configs.items():
            ov = (cfg_data.get("summary") or {}).get("overall") or {}
            lines.append(
                f"| `{label}` | {ov.get('runs_count', 0)} "
                f"| {_fmt_ms(ov.get('faithfulness_score', {}), pct=True, digits=1)} "
                f"| {_fmt_ms(ov.get('srr', {}), pct=True, digits=1)} "
                f"| {_fmt_ms(ov.get('citation_validity_rate', {}), pct=True, digits=1)} "
                f"| {_fmt_ms(ov.get('anl_loops', {}), pct=False, digits=2)} "
                f"| {_fmt_ms(ov.get('coherence_score', {}), pct=False, digits=2)} "
                f"| {_fmt_ms(ov.get('latency_seconds', {}), pct=False, digits=1)} "
                f"| ${ov.get('estimated_cost_usd', {}).get('mean', 0):.4f} |"
            )

    # Error analysis section (W6-5)
    lines.extend(["", "## 4. Danh sách Case cần phân tích lỗi (W6-5)", ""])
    flagged = 0
    for r in runs:
        judge = r.get("judge") or {}
        faith = judge.get("faithfulness_score")
        srr = judge.get("srr")
        errs = r.get("errors") or []
        hallucinated = judge.get("hallucinated_claims") or []
        if r.get("status") != "COMPLETED" or (faith is not None and faith < 0.90) or (srr is not None and srr < 0.75) or errs:
            flagged += 1
            lines.append(
                f"- **{r.get('tc_id')} (run {r.get('run_index')}, status={r.get('status')})**: "
                f"Faithfulness={faith}, SRR={srr}, Loops={r.get('loop_count')}, "
                f"Hallucinated={len(hallucinated)}, Errors={len(errs)}"
            )
            for h in hallucinated[:3]:
                lines.append(f"  - *Unsupported claim:* {h}")
            for e in errs[:3]:
                lines.append(f"  - *Error/Warning:* {e}")
    if flagged == 0:
        lines.append("- Không có run nào bị gắn cờ lỗi nghiêm trọng.")

    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Markdown summary tables from benchmark JSON")
    parser.add_argument(
        "--input",
        type=str,
        default=str(REPO_ROOT / "evaluation" / "benchmark_results.json"),
    )
    parser.add_argument(
        "--ablation",
        nargs="*",
        default=[],
        help="Optional ablation JSON files in label=path format",
    )
    parser.add_argument(
        "--baseline-v1",
        type=str,
        default=None,
        help="Optional pre-refinement v1 benchmark JSON for W6-5 v1-vs-v2 comparison",
    )
    parser.add_argument(
        "--calibration",
        type=str,
        default=None,
        help="Optional W6-2 calibration_report.json path",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=str(REPO_ROOT / "evaluation" / "benchmark_summary.md"),
    )
    args = parser.parse_args()

    main_data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    v1_data = (
        json.loads(Path(args.baseline_v1).read_text(encoding="utf-8"))
        if args.baseline_v1 and Path(args.baseline_v1).exists()
        else None
    )
    cal_data = (
        json.loads(Path(args.calibration).read_text(encoding="utf-8"))
        if args.calibration and Path(args.calibration).exists()
        else None
    )
    ablations: dict[str, dict[str, Any]] = {}
    for spec in args.ablation:
        if "=" in spec:
            label, path_str = spec.split("=", 1)
            p = Path(path_str)
            if p.exists():
                ablations[label] = json.loads(p.read_text(encoding="utf-8"))

    md = build_markdown_report(
        main_data,
        ablation_files=ablations or None,
        baseline_v1_data=v1_data,
        calibration_data=cal_data,
    )
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    print(f"Wrote Markdown benchmark analysis to: {out.resolve()}")


if __name__ == "__main__":
    main()
