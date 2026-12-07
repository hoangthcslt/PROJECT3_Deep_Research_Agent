"""
CLI Entrypoint for Week 6 Experimental Benchmark (W6-1, W6-2, W6-4, W6-6).

Usage examples:
    # Smoke test 1 TC x 1 run with Gemini agent + Claude Judge:
    python scripts/run_benchmark.py --tcs TC01 --runs 1

    # Full W6-1 + W6-2 benchmark (10 TCs x 3 runs, resumable):
    python scripts/run_benchmark.py --runs 3 --output evaluation/benchmark_results.json

    # W6-4 Ablation runs:
    python scripts/run_benchmark.py --mode no_reflector --runs 1 --output evaluation/ablation_no_reflector.json
    python scripts/run_benchmark.py --mode no_citation_guard --runs 1 --output evaluation/ablation_no_citation_guard.json
    python scripts/run_benchmark.py --mode no_hitl --runs 1 --output evaluation/ablation_no_hitl.json
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path
from typing import Any

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.evaluation.runner import AblationMode, run_benchmark_suite


def _print_summary_table(payload: dict[str, Any]) -> None:
    summary = payload.get("summary") or {}
    overall = summary.get("overall") or {}
    print("\n" + "=" * 78)
    print(
        f"BENCHMARK SUMMARY | Mode={payload.get('mode')} | "
        f"Agent={payload.get('agent_model')} | Judge={payload.get('judge_model')}"
    )
    print(
        f"Completed: {summary.get('completed_runs', 0)}/{summary.get('total_runs_recorded', 0)} "
        f"(Failed: {summary.get('failed_runs', 0)})"
    )
    print("-" * 78)
    print(f"  Faithfulness (Judge) : {overall.get('faithfulness_score', {}).get('mean', 0):.4f} "
          f"(+/- {overall.get('faithfulness_score', {}).get('std', 0):.4f})")
    print(f"  SRR (Judge)          : {overall.get('srr', {}).get('mean', 0):.4f} "
          f"(+/- {overall.get('srr', {}).get('std', 0):.4f})")
    print(f"  Citation Validity    : {overall.get('citation_validity_rate', {}).get('mean', 0):.4f} "
          f"(+/- {overall.get('citation_validity_rate', {}).get('std', 0):.4f})")
    print(f"  ANL (Avg Loops)      : {overall.get('anl_loops', {}).get('mean', 0):.2f} "
          f"(+/- {overall.get('anl_loops', {}).get('std', 0):.2f})")
    print(f"  Coherence (1-5)      : {overall.get('coherence_score', {}).get('mean', 0):.2f}")
    print(f"  Latency p50 / p95    : {overall.get('latency_seconds', {}).get('p50', 0):.1f}s / "
          f"{overall.get('latency_seconds', {}).get('p95', 0):.1f}s")
    print(f"  Tokens mean / p95    : {overall.get('tokens_used', {}).get('mean', 0):,.0f} / "
          f"{overall.get('tokens_used', {}).get('p95', 0):,.0f}")
    print(f"  Cost mean (USD)      : ${overall.get('estimated_cost_usd', {}).get('mean', 0):.5f}")
    print("=" * 78)


def main() -> None:
    parser = argparse.ArgumentParser(description="Mowsis Week 6 Benchmark Runner (W6-1..W6-6)")
    parser.add_argument(
        "--tcs",
        nargs="*",
        default=None,
        help="Optional subset of TC IDs, e.g. --tcs TC01 TC02 TC10 (default: all TC01-TC10)",
    )
    parser.add_argument("--runs", type=int, default=3, help="Runs per test case (default: 3)")
    parser.add_argument(
        "--mode",
        choices=["full", "no_reflector", "no_citation_guard", "no_hitl"],
        default="full",
        help="Execution mode (default: full)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=str(REPO_ROOT / "evaluation" / "benchmark_results.json"),
        help="Output JSON path (resumable checkpoint)",
    )
    parser.add_argument(
        "--no-resume",
        action="store_true",
        help="Start fresh instead of resuming existing output file",
    )
    parser.add_argument(
        "--no-judge",
        action="store_true",
        help="Skip LLM-as-a-Judge pass (can run judge later with resume)",
    )
    parser.add_argument(
        "--rejudge",
        action="store_true",
        help="Re-run independent LLM-as-a-Judge on already-completed runs without re-running the agent",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=3.0,
        help="Delay in seconds between consecutive runs to avoid burst 429s",
    )
    parser.add_argument(
        "--agent-provider",
        choices=["gemini", "claude"],
        default="gemini",
        help="Force agent LLM provider (default: gemini so Claude stays independent judge)",
    )
    parser.add_argument(
        "--enable-neo4j",
        action="store_true",
        help="Keep Neo4j enabled during benchmark (default: off to avoid paused Aura stalls)",
    )
    parser.add_argument(
        "--skip-live-link-check",
        action="store_true",
        help="Disable live HTTP link checks inside Citation Guard",
    )
    parser.add_argument("--verbose", action="store_true", help="Enable INFO logging")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    # Always show evaluation progress logs
    logging.getLogger("app.evaluation").setLevel(logging.INFO)

    settings.llm_provider = args.agent_provider
    mode: AblationMode = args.mode
    out_path = Path(args.output)

    payload = asyncio.run(
        run_benchmark_suite(
            output_path=out_path,
            tc_ids=args.tcs,
            runs_per_tc=args.runs,
            mode=mode,
            resume=not args.no_resume,
            run_judge=not args.no_judge,
            rejudge=args.rejudge,
            delay_between_runs=args.delay,
            enable_neo4j=args.enable_neo4j,
            enable_live_link_check=not args.skip_live_link_check,
        )
    )
    _print_summary_table(payload)
    print(f"Saved results to: {out_path.resolve()}")


if __name__ == "__main__":
    main()
