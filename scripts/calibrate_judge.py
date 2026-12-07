"""
CLI Utility for W6-2 Judge Calibration (Manual Claim Labeling & Agreement Score).

Two subcommands:
1. export: Sample 20-30 blinded claims from `benchmark_results.json` into CSV + Markdown.
2. score : Compute human-vs-Claude agreement rate, Cohen's Kappa, precision/recall/F1.

Usage:
    python scripts/calibrate_judge.py export --input evaluation/benchmark_results.json --out-dir evaluation/calibration --count 30
    python scripts/calibrate_judge.py score --csv evaluation/calibration/manual_labeling_claims.csv --key evaluation/calibration/judge_blind_key.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.evaluation.judge import (
    export_claims_for_manual_labeling,
    score_manual_calibration,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="W6-2 LLM-as-a-Judge Human Calibration Tool")
    sub = parser.add_subparsers(dest="command", required=True)

    p_exp = sub.add_parser("export", help="Export 20-30 blinded claims for manual human labeling")
    p_exp.add_argument(
        "--input",
        type=str,
        default=str(REPO_ROOT / "evaluation" / "benchmark_results.json"),
        help="Path to judged benchmark_results.json",
    )
    p_exp.add_argument(
        "--out-dir",
        type=str,
        default=str(REPO_ROOT / "evaluation" / "calibration"),
        help="Directory for manual_labeling_claims.csv, guide.md, and judge_blind_key.json",
    )
    p_exp.add_argument("--count", type=int, default=30, help="Number of claims to export (20-30)")
    p_exp.add_argument("--seed", type=int, default=42, help="Random seed for stratified sampling")

    p_score = sub.add_parser("score", help="Score human labels against blinded Claude Judge")
    p_score.add_argument(
        "--csv",
        type=str,
        default=str(REPO_ROOT / "evaluation" / "calibration" / "manual_labeling_claims.csv"),
        help="Path to human-labeled CSV file",
    )
    p_score.add_argument(
        "--key",
        type=str,
        default=str(REPO_ROOT / "evaluation" / "calibration" / "judge_blind_key.json"),
        help="Path to judge_blind_key.json",
    )
    p_score.add_argument(
        "--output",
        type=str,
        default=str(REPO_ROOT / "evaluation" / "calibration" / "calibration_report.json"),
        help="Where to write calibration JSON summary",
    )

    args = parser.parse_args()

    if args.command == "export":
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
        runs = list(data.get("runs") or [])
        res = export_claims_for_manual_labeling(
            runs,
            output_dir=Path(args.out_dir),
            target_count=args.count,
            seed=args.seed,
        )
        print(f"Exported {res['exported_count']} blinded claims:")
        print(f"  CSV   : {res['csv_path']}")
        print(f"  Guide : {res['md_path']}")
        print(f"  Key   : {res['key_path']} (do not peek before labeling!)")

    elif args.command == "score":
        report = score_manual_calibration(Path(args.csv), Path(args.key))
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

        cm = report["confusion_matrix"]
        print("=" * 66)
        print("W6-2 HUMAN vs CLAUDE LLM-AS-A-JUDGE CALIBRATION REPORT")
        print("-" * 66)
        print(f"  Labeled items     : {report['n_items']} (unlabeled: {report['unlabeled_count']})")
        print(f"  Raw Agreement     : {report['raw_agreement'] * 100:.2f}%")
        print(f"  Cohen's Kappa     : {report['cohens_kappa']:.4f}")
        print(f"  Judge Precision   : {report['judge_precision'] * 100:.2f}%")
        print(f"  Judge Recall      : {report['judge_recall'] * 100:.2f}%")
        print(f"  Judge F1          : {report['judge_f1'] * 100:.2f}%")
        print(f"  Confusion Matrix  : TP={cm['tp']} FP={cm['fp']} FN={cm['fn']} TN={cm['tn']}")
        print(f"  Disagreements     : {len(report['disagreements'])}")
        print("=" * 66)
        print(f"Saved calibration report to: {out_path.resolve()}")


if __name__ == "__main__":
    main()
