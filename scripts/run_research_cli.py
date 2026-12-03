"""
CLI Research Pipeline Runner (W4-7).
Interactive terminal runner for Mowsis Deep Research Agent.
Supports HITL 1 (Plan Approval), HITL 2 (Source Curation), and HITL 3 (Report Review).

Usage:
    python scripts/run_research_cli.py -t "Multi-Head Attention mechanisms in Transformers"
    python scripts/run_research_cli.py --no-hitl -t "Comparison between LangGraph and CrewAI"
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import uuid
from pathlib import Path
from typing import Any

# Fix Windows event loop policy for async DB / sub-processes
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Ensure backend root is on PYTHONPATH
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.graph.workflow import build_research_graph
from app.models.budget import SessionBudget, estimate_gemini_cost_usd


def estimate_cost_usd(input_tokens: int, output_tokens: int = 0) -> float:
    """Cost estimation based on Spec 03 Gemini 2.5 Flash rates ($0.30/1M in, $2.50/1M out)."""
    return estimate_gemini_cost_usd(input_tokens, output_tokens)


async def run_cli_session(
    topic: str,
    depth: str = "standard",
    year_range: tuple[int | None, int | None] | None = None,
    pdf_path: str | None = None,
    auto_approve: bool = False,
    output_file: str | None = None,
) -> None:
    session_id = f"cli_{uuid.uuid4().hex[:8]}"
    print("=" * 70)
    print("🚀 Mowsis Deep Research Agent — Interactive CLI Runner")
    print(f"Session ID : {session_id}")
    print(f"Topic      : {topic}")
    print(f"Depth      : {depth.upper()} (Max loops: {3 if depth == 'deep' else (2 if depth == 'standard' else 1)})")
    if year_range:
        print(f"Years      : {year_range[0] or 'Any'} to {year_range[1] or 'Present'}")
    if pdf_path:
        print(f"PDF Input  : {pdf_path}")
    if auto_approve:
        print("Mode       : FULLY AUTOMATED (--no-hitl)")
    print("=" * 70)

    max_loops = 3 if depth == "deep" else (2 if depth == "standard" else 1)
    uploaded_files = [pdf_path] if pdf_path and os.path.exists(pdf_path) else []

    initial_state = {
        "session_id": session_id,
        "research_question": topic,
        "depth": depth,
        "year_range": year_range,
        "user_uploaded_files": uploaded_files,
        "max_loops": max_loops,
        "max_rewrites": 2,
    }

    checkpointer = MemorySaver()
    graph = build_research_graph(checkpointer=checkpointer)
    budget = SessionBudget(max_loops=max_loops, max_rewrites=2)
    config = {"configurable": {"thread_id": session_id, "budget": budget}}

    current_command: Any = initial_state

    while True:
        # Stream graph until next interrupt or completion
        async for _ in graph.astream(current_command, config=config):
            pass

        state = graph.get_state(config)

        # Check if pipeline finished
        if len(state.next) == 0:
            print("\n" + "=" * 70)
            print("🎉 RESEARCH PIPELINE COMPLETED!")
            final_status = state.values.get("status", "UNKNOWN")
            tokens = state.values.get("tokens_used", 0)
            in_tokens = state.values.get("input_tokens", 0)
            out_tokens = state.values.get("output_tokens", 0)
            cost = (
                estimate_cost_usd(in_tokens, out_tokens)
                if (in_tokens or out_tokens)
                else estimate_cost_usd(tokens, 0)
            )
            print(f"Final Status: {final_status}")
            print(
                f"Total Tokens: {tokens:,} (in={in_tokens:,}, out={out_tokens:,}, ~${cost:.4f} USD)"
            )

            report = state.values.get("final_report") or state.values.get("report")
            if report:
                out_path = output_file or f"report_{session_id}.md"
                with open(out_path, "w", encoding="utf-8") as f:
                    f.write(report)
                print(f"📄 Report written to: {os.path.abspath(out_path)}")
            break

        # Check for interrupts
        interrupt_data = state.tasks[0].interrupts[0].value if state.tasks[0].interrupts else {}
        int_type = interrupt_data.get("type", "")

        # ── HITL 1: Plan Approval ──
        if int_type == "WAITING_PLAN_APPROVAL":
            plan = interrupt_data.get("plan", [])
            print("\n📋 [HITL 1] RESEARCH PLAN GENERATED:")
            for i, sq in enumerate(plan, 1):
                print(f"  {i}. [{sq.get('target_source')}] {sq.get('question')}")

            if auto_approve:
                print("⚡ Auto-approving research plan...")
                current_command = Command(resume={"action": "approve"})
                continue

            print("\nActions: [1] Approve and proceed  [2] Cancel session")
            choice = input("Select action (default: 1): ").strip()
            if choice == "2":
                current_command = Command(resume={"action": "cancel"})
            else:
                current_command = Command(resume={"action": "approve"})

        # ── HITL 2: Source Curation ──
        elif int_type == "WAITING_SOURCE_CURATION":
            sources = interrupt_data.get("sources", [])
            print(f"\n🔍 [HITL 2] CANDIDATE SOURCES FOUND ({len(sources)} sources):")
            for i, s in enumerate(sources, 1):
                title = s.get("title", "Untitled")[:60]
                stype = s.get("source_type", "")
                tier = s.get("tier", 2)
                year = s.get("year") or "n.d."
                print(f"  {i:2d}. [{s.get('source_id')}] (Tier {tier}, {stype}, {year}) {title}")

            if auto_approve:
                print("⚡ Auto-approving all sources...")
                current_command = Command(resume={"action": "approve", "approved_ids": [s["source_id"] for s in sources]})
                continue

            print("\nEnter source numbers to curate (e.g., '1,2,3', 'all', or 'cancel'):")
            choice = input("Selection (default: all): ").strip().lower()

            if choice == "cancel":
                current_command = Command(resume={"action": "cancel"})
            elif choice in ("", "all"):
                current_command = Command(resume={"action": "approve", "approved_ids": [s["source_id"] for s in sources]})
            else:
                try:
                    indices = [int(x.strip()) - 1 for x in choice.split(",") if x.strip().isdigit()]
                    selected_ids = [sources[idx]["source_id"] for idx in indices if 0 <= idx < len(sources)]
                    current_command = Command(resume={"action": "approve", "approved_ids": selected_ids})
                except Exception:
                    current_command = Command(resume={"action": "approve", "approved_ids": [s["source_id"] for s in sources]})

        # ── HITL 3: Report Review ──
        elif int_type == "WAITING_REPORT_APPROVAL":
            report_draft = interrupt_data.get("report_draft", "")
            rewrite_count = interrupt_data.get("rewrite_count", 0)
            max_rewrites = interrupt_data.get("max_rewrites", 2)

            print(f"\n📝 [HITL 3] SURVEY REPORT DRAFT READY (Rewrite {rewrite_count}/{max_rewrites}):")
            print("-" * 70)
            preview = report_draft[:800] + ("\n... [remaining text truncated] ..." if len(report_draft) > 800 else "")
            print(preview)
            print("-" * 70)

            if auto_approve:
                print("⚡ Auto-approving final report...")
                current_command = Command(resume={"action": "approve"})
                continue

            if rewrite_count < max_rewrites:
                print("\nActions: [1] Approve report  [2] Request rewrite with feedback  [3] Cancel")
                choice = input("Select action (default: 1): ").strip()
                if choice == "2":
                    feedback = input("Enter revision feedback: ").strip()
                    sections_input = input("Enter sections to rewrite (comma-separated, or Enter for all): ").strip()
                    sections = [s.strip() for s in sections_input.split(",") if s.strip()] if sections_input else []
                    current_command = Command(resume={"action": "rewrite", "feedback": feedback, "sections": sections})
                elif choice == "3":
                    current_command = Command(resume={"action": "cancel"})
                else:
                    current_command = Command(resume={"action": "approve"})
            else:
                print(f"\nReached max rewrites ({max_rewrites}). Actions: [1] Approve  [2] Cancel")
                choice = input("Select action (default: 1): ").strip()
                if choice == "2":
                    current_command = Command(resume={"action": "cancel"})
                else:
                    current_command = Command(resume={"action": "approve"})

        else:
            print(f"⚠️ Unknown interrupt '{int_type}'. Continuing...")
            current_command = Command(resume={})


def main() -> None:
    parser = argparse.ArgumentParser(description="Mowsis Deep Research Agent CLI")
    parser.add_argument("-t", "--topic", required=True, help="Research question or topic")
    parser.add_argument("-d", "--depth", choices=["quick", "standard", "deep"], default="standard", help="Search depth")
    parser.add_argument("--year-from", type=int, default=None, help="Minimum publication year")
    parser.add_argument("--year-to", type=int, default=None, help="Maximum publication year")
    parser.add_argument("--pdf", type=str, default=None, help="Optional local PDF path")
    parser.add_argument("--no-hitl", action="store_true", help="Auto-approve all HITL checkpoints")
    parser.add_argument("-o", "--output", type=str, default=None, help="Output Markdown report path")

    args = parser.parse_args()

    year_range = None
    if args.year_from or args.year_to:
        year_range = (args.year_from, args.year_to)

    asyncio.run(
        run_cli_session(
            topic=args.topic,
            depth=args.depth,
            year_range=year_range,
            pdf_path=args.pdf,
            auto_approve=args.no_hitl,
            output_file=args.output,
        )
    )


if __name__ == "__main__":
    main()
