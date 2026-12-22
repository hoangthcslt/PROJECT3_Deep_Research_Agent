"""
Pytest fixtures for browser E2E tests (W5-8).

Spins up:
1. Deterministic FakeLLM demo backend (`scripts/run_demo_backend.py`) on a free localhost port.
2. React + Vite frontend (`frontend/`) pointed at that backend via VITE_API_URL / VITE_WS_URL.
3. Headless Chromium via Playwright (set `E2E_HEADED=1` to watch in a visible window).

Imports `playwright` lazily inside fixtures so unit-only environments can still collect
and deselect `tests/e2e` via `pytest -m "not integration and not e2e"` without error.
"""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx
import pytest

if TYPE_CHECKING:
    from playwright.sync_api import Browser, BrowserContext, Page

REPO_ROOT = Path(__file__).resolve().parents[3]
DEMO_BACKEND_SCRIPT = REPO_ROOT / "scripts" / "run_demo_backend.py"
FRONTEND_DIR = REPO_ROOT / "frontend"
VITE_BIN = FRONTEND_DIR / "node_modules" / "vite" / "bin" / "vite.js"


@dataclass(frozen=True)
class E2EServers:
    """Running local backend and frontend URLs for browser E2E tests."""

    backend_url: str
    frontend_url: str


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
            log_tail = log_path.read_text(encoding="utf-8", errors="replace")[-2000:]
            raise RuntimeError(
                f"Server process exited prematurely (code={proc.returncode}) while waiting for {url}.\n"
                f"--- Log tail ({log_path.name}) ---\n{log_tail}"
            )
        try:
            resp = httpx.get(url, timeout=1.5)
            if resp.status_code == 200:
                return
            last_err = f"HTTP {resp.status_code}"
        except Exception as exc:
            last_err = str(exc)
        time.sleep(0.25)

    log_tail = log_path.read_text(encoding="utf-8", errors="replace")[-2000:]
    raise TimeoutError(
        f"Timed out after {timeout_seconds}s waiting for {url} (last error: {last_err}).\n"
        f"--- Log tail ({log_path.name}) ---\n{log_tail}"
    )


def _terminate_process(proc: subprocess.Popen[Any]) -> None:
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


@pytest.fixture(scope="session")
def e2e_servers(tmp_path_factory: pytest.TempPathFactory) -> Iterator[E2EServers]:
    """Start the FakeLLM demo backend and Vite frontend on isolated local ports."""
    if not DEMO_BACKEND_SCRIPT.exists():
        pytest.fail(f"Demo backend script not found: {DEMO_BACKEND_SCRIPT}")
    if not VITE_BIN.exists():
        pytest.fail(
            f"Vite binary not found at {VITE_BIN}. Run `npm ci` inside `frontend/` first."
        )

    logs_dir = tmp_path_factory.mktemp("e2e_server_logs")
    backend_log = logs_dir / "demo_backend.log"
    frontend_log = logs_dir / "vite_frontend.log"

    backend_port = int(os.getenv("E2E_BACKEND_PORT", "0")) or _find_free_port()
    frontend_port = int(os.getenv("E2E_FRONTEND_PORT", "0")) or _find_free_port()

    backend_url = f"http://127.0.0.1:{backend_port}"
    frontend_url = f"http://127.0.0.1:{frontend_port}"

    backend_env = os.environ.copy()
    backend_env["CORS_ORIGINS"] = f"{frontend_url},http://localhost:{frontend_port}"
    backend_env["DEMO_DELAY_SCALE"] = os.getenv("E2E_DELAY_SCALE", "0.05")
    backend_env["PYTHONUNBUFFERED"] = "1"

    frontend_env = os.environ.copy()
    frontend_env["VITE_API_URL"] = f"{backend_url}/api/v1"
    frontend_env["VITE_WS_URL"] = f"ws://127.0.0.1:{backend_port}"

    with backend_log.open("wb") as be_out, frontend_log.open("wb") as fe_out:
        backend_proc = subprocess.Popen(
            [
                sys.executable,
                str(DEMO_BACKEND_SCRIPT),
                "--host",
                "127.0.0.1",
                "--port",
                str(backend_port),
                "--delay-scale",
                backend_env["DEMO_DELAY_SCALE"],
            ],
            cwd=str(REPO_ROOT),
            env=backend_env,
            stdout=be_out,
            stderr=subprocess.STDOUT,
        )

        frontend_proc: subprocess.Popen[bytes] | None = None
        try:
            _wait_for_http_ok(f"{backend_url}/health", backend_proc, backend_log, timeout_seconds=30.0)

            frontend_proc = subprocess.Popen(
                [
                    "node",
                    str(VITE_BIN),
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(frontend_port),
                    "--strictPort",
                    "--bypass-lock",
                ],
                cwd=str(FRONTEND_DIR),
                env=frontend_env,
                stdout=fe_out,
                stderr=subprocess.STDOUT,
            )
            _wait_for_http_ok(frontend_url, frontend_proc, frontend_log, timeout_seconds=30.0)

            yield E2EServers(backend_url=backend_url, frontend_url=frontend_url)
        finally:
            if frontend_proc is not None:
                _terminate_process(frontend_proc)
            _terminate_process(backend_proc)


@pytest.fixture(scope="session")
def browser(e2e_servers: E2EServers) -> Iterator[Browser]:
    """Launch a single Chromium browser instance shared across E2E tests."""
    sync_api = pytest.importorskip(
        "playwright.sync_api",
        reason="Playwright is required for E2E tests (install backend/requirements-e2e.txt).",
    )
    headed = os.getenv("E2E_HEADED", "").lower() in ("1", "true", "yes")

    # On Windows, importing `app.main` during pytest collection switches asyncio to
    # WindowsSelectorEventLoopPolicy (required by psycopg), which cannot spawn
    # subprocesses needed by Playwright's driver. Restore Proactor policy for the
    # Playwright driver loop (the demo backend runs in its own subprocess).
    previous_policy: asyncio.AbstractEventLoopPolicy | None = None
    if sys.platform == "win32":
        previous_policy = asyncio.get_event_loop_policy()
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

    try:
        with sync_api.sync_playwright() as p:
            launched = p.chromium.launch(headless=not headed)
            try:
                yield launched
            finally:
                launched.close()
    finally:
        if previous_policy is not None:
            asyncio.set_event_loop_policy(previous_policy)


@pytest.fixture()
def browser_context(browser: Browser) -> Iterator[BrowserContext]:
    """Provide an isolated browser context per test with downloads enabled."""
    context = browser.new_context(
        viewport={"width": 1280, "height": 900},
        accept_downloads=True,
    )
    context.set_default_timeout(15_000)
    try:
        yield context
    finally:
        context.close()


@pytest.fixture()
def page(browser_context: BrowserContext) -> Iterator[Page]:
    """Provide a fresh Playwright page per test."""
    p = browser_context.new_page()
    try:
        yield p
    finally:
        p.close()
