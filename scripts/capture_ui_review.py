"""
Capture standardized UI review screenshots at 1440px (desktop) and 390px (mobile)
across all 4 screens and 3 HITL checkpoints using the offline FakeLLM demo backend.

Usage:
    backend\\.venv\\Scripts\\python.exe scripts/capture_ui_review.py --out docs/ui-review/phase-1/before
"""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx

if TYPE_CHECKING:
    from playwright.sync_api import Browser, Page

REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_BACKEND_SCRIPT = REPO_ROOT / "scripts" / "run_demo_backend.py"
FRONTEND_DIR = REPO_ROOT / "frontend"
VITE_BIN = FRONTEND_DIR / "node_modules" / "vite" / "bin" / "vite.js"

VIEWPORTS: tuple[tuple[str, int, int], ...] = (
    ("1440", 1440, 900),
    ("390", 390, 844),
)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        return int(sock.getsockname()[1])


def _wait_for_http_ok(
    url: str,
    proc: subprocess.Popen[Any],
    log_path: Path,
    timeout_seconds: float = 30.0,
) -> None:
    deadline = time.monotonic() + timeout_seconds
    last_err = ""
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-1500:]
            raise RuntimeError(f"Process exited early ({proc.returncode}) for {url}:\n{tail}")
        try:
            resp = httpx.get(url, timeout=1.5)
            if resp.status_code == 200:
                return
            last_err = f"HTTP {resp.status_code}"
        except httpx.HTTPError as exc:
            last_err = str(exc)
        time.sleep(0.25)
    raise TimeoutError(f"Timed out waiting for {url} ({last_err})")


def _terminate(proc: subprocess.Popen[Any] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=4)


def _capture_flow_for_viewport(
    browser: Browser,
    frontend_url: str,
    out_dir: Path,
    label: str,
    width: int,
    height: int,
) -> None:
    vp_dir = out_dir / f"w{label}"
    vp_dir.mkdir(parents=True, exist_ok=True)

    context = browser.new_context(viewport={"width": width, "height": height})
    context.set_default_timeout(20_000)
    page: Page = context.new_page()
    try:
        # 1. Research Input (Screen 1 — default closed + expanded Advanced Options)
        page.goto(frontend_url, wait_until="networkidle")
        page.wait_for_timeout(300)
        page.screenshot(path=str(vp_dir / "01_input.png"), full_page=True)

        adv_btn = page.get_by_role("button", name=re.compile("Tùy chọn nâng cao"))
        if adv_btn.count() > 0:
            adv_btn.click()
            page.wait_for_timeout(200)
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(150)
            page.screenshot(path=str(vp_dir / "01b_input_advanced.png"), full_page=False)
            page.evaluate("window.scrollTo(0, 0)")
            adv_btn.click()

        # Fill topic & start session
        topic = "So sánh kiến trúc LangGraph, CrewAI và AutoGen trong hệ thống Multi-Agent"
        page.locator("#research-question").fill(topic)
        page.locator("button[type='submit']").click()
        page.wait_for_url(re.compile(r".*/research/[0-9a-f-]+$"))
        session_id = page.url.rsplit("/", 1)[-1]

        # 2. HITL 1 — Plan Approval
        hitl1 = page.get_by_role("dialog", name="Phê duyệt kế hoạch nghiên cứu")
        hitl1.wait_for(state="visible")
        page.wait_for_timeout(250)
        page.screenshot(path=str(vp_dir / "02_hitl1_plan.png"), full_page=False)
        hitl1.get_by_role("button", name=re.compile("Phê duyệt nguyên bản")).click()
        hitl1.wait_for(state="hidden")

        # 3. HITL 2 — Source Curation
        hitl2 = page.get_by_role("dialog", name="Tuyển chọn nguồn tài liệu")
        hitl2.wait_for(state="visible")
        page.wait_for_timeout(250)
        page.screenshot(path=str(vp_dir / "03_hitl2_sources.png"), full_page=False)
        hitl2.get_by_role("button", name=re.compile("Xác nhận đọc sâu")).click()
        hitl2.wait_for(state="hidden")

        # 4. HITL 3 — Report Review
        hitl3 = page.get_by_role("dialog", name="Duyệt báo cáo nháp")
        hitl3.wait_for(state="visible")
        page.wait_for_timeout(250)
        page.screenshot(path=str(vp_dir / "04_hitl3_report.png"), full_page=False)
        hitl3.get_by_role("button", name=re.compile("Phê duyệt & Xuất bản")).click()
        hitl3.wait_for(state="hidden")

        # 5. Progress Completed (Screen 2)
        page.locator(".success-banner").wait_for(state="visible")
        page.wait_for_timeout(250)
        page.screenshot(path=str(vp_dir / "05_progress.png"), full_page=True)

        # 6. Report View (Screen 3)
        page.goto(f"{frontend_url}/report/{session_id}", wait_until="networkidle")
        page.locator("article.markdown-body h1").wait_for(state="visible")
        page.wait_for_timeout(300)
        page.screenshot(path=str(vp_dir / "06_report.png"), full_page=True)

        # Click first citation pill if present to capture citation popover / rail state
        first_pill = page.locator("article.markdown-body button.citation-pill").first
        if first_pill.count() > 0:
            first_pill.click()
            page.wait_for_timeout(250)
            page.screenshot(path=str(vp_dir / "06b_report_citation.png"), full_page=False)

        # 7. Knowledge Graph (Screen 4 — overview + selected node detail)
        page.goto(f"{frontend_url}/graph/{session_id}", wait_until="networkidle")
        page.locator(".graph-canvas canvas").wait_for(state="visible")
        page.wait_for_timeout(1100)
        page.screenshot(path=str(vp_dir / "07_graph.png"), full_page=False)

        first_quick_node = page.locator(".mws-quick-nodes button.mws-rel-btn").first
        if first_quick_node.count() > 0:
            first_quick_node.click()
            page.wait_for_timeout(400)
            page.screenshot(path=str(vp_dir / "07b_graph_selected.png"), full_page=False)
    finally:
        context.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture UI review screenshots at 1440px and 390px.")
    parser.add_argument("--out", required=True, help="Output directory (e.g. docs/ui-review/phase-1/before)")
    args = parser.parse_args()

    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = REPO_ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    from playwright.sync_api import sync_playwright

    backend_port = _find_free_port()
    frontend_port = _find_free_port()
    backend_url = f"http://127.0.0.1:{backend_port}"
    frontend_url = f"http://127.0.0.1:{frontend_port}"

    backend_env = os.environ.copy()
    backend_env["CORS_ORIGINS"] = f"{frontend_url},http://localhost:{frontend_port}"
    backend_env["DEMO_DELAY_SCALE"] = "0.04"
    backend_env["PYTHONUNBUFFERED"] = "1"

    frontend_env = os.environ.copy()
    frontend_env["VITE_API_URL"] = f"{backend_url}/api/v1"
    frontend_env["VITE_WS_URL"] = f"ws://127.0.0.1:{backend_port}"

    with tempfile.TemporaryDirectory(prefix="mowsis_ui_review_", ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        backend_log = tmp_path / "backend.log"
        frontend_log = tmp_path / "frontend.log"

        backend_proc: subprocess.Popen[bytes] | None = None
        frontend_proc: subprocess.Popen[bytes] | None = None

        with backend_log.open("wb") as be_out, frontend_log.open("wb") as fe_out:
            try:
                backend_proc = subprocess.Popen(
                    [
                        sys.executable,
                        str(DEMO_BACKEND_SCRIPT),
                        "--host",
                        "127.0.0.1",
                        "--port",
                        str(backend_port),
                        "--delay-scale",
                        "0.04",
                    ],
                    cwd=str(REPO_ROOT),
                    env=backend_env,
                    stdout=be_out,
                    stderr=subprocess.STDOUT,
                )
                _wait_for_http_ok(f"{backend_url}/health", backend_proc, backend_log)

                frontend_proc = subprocess.Popen(
                    [
                        "node",
                        str(VITE_BIN),
                        "--host",
                        "127.0.0.1",
                        "--port",
                        str(frontend_port),
                        "--strictPort",
                    ],
                    cwd=str(FRONTEND_DIR),
                    env=frontend_env,
                    stdout=fe_out,
                    stderr=subprocess.STDOUT,
                )
                _wait_for_http_ok(frontend_url, frontend_proc, frontend_log)

                if sys.platform == "win32":
                    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

                with sync_playwright() as p:
                    browser = p.chromium.launch(headless=True)
                    try:
                        for label, width, height in VIEWPORTS:
                            _capture_flow_for_viewport(
                                browser=browser,
                                frontend_url=frontend_url,
                                out_dir=out_dir,
                                label=label,
                                width=width,
                                height=height,
                            )
                            print(f"Captured {label}px screenshots -> {out_dir / f'w{label}'}")
                    finally:
                        browser.close()
            finally:
                _terminate(frontend_proc)
                _terminate(backend_proc)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
