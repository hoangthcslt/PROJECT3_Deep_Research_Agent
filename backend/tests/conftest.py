"""
Shared pytest configuration.

- Tests are auto-marked by folder: tests/unit -> `unit`, tests/integration -> `integration`,
  tests/e2e -> `e2e`.
- Unit tests run with outbound network blocked (only loopback is allowed, which asyncio
  needs internally on Windows). A unit test that tries to reach the internet fails loudly.
"""

from __future__ import annotations

import ipaddress
import socket
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

_TESTS_DIR = Path(__file__).parent
_FOLDER_MARKERS = {"unit": "unit", "integration": "integration", "e2e": "e2e"}


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Attach a marker to each test based on the sub-folder it lives in."""
    for item in items:
        try:
            rel = Path(str(item.fspath)).resolve().relative_to(_TESTS_DIR.resolve())
        except ValueError:
            continue
        marker = _FOLDER_MARKERS.get(rel.parts[0]) if rel.parts else None
        if marker:
            item.add_marker(getattr(pytest.mark, marker))


class NetworkBlockedError(RuntimeError):
    """Raised when a unit test attempts an outbound network connection."""


def _is_loopback(address: Any) -> bool:
    if not isinstance(address, tuple) or not address:
        return True  # AF_UNIX paths and similar local sockets
    host = address[0]
    if host in ("localhost", ""):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@pytest.fixture(autouse=True)
def _block_network_in_unit_tests(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Iterator[None]:
    """Block non-loopback socket connections for tests marked `unit`."""
    if request.node.get_closest_marker("unit") is None:
        yield
        return

    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def guarded_connect(self: socket.socket, address: Any) -> Any:
        if not _is_loopback(address):
            raise NetworkBlockedError(f"Unit tests must not use the network (tried {address!r})")
        return real_connect(self, address)

    def guarded_connect_ex(self: socket.socket, address: Any) -> Any:
        if not _is_loopback(address):
            raise NetworkBlockedError(f"Unit tests must not use the network (tried {address!r})")
        return real_connect_ex(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)
    monkeypatch.setattr("app.config.settings.enable_live_citation_link_check", False)
    monkeypatch.setattr("app.tools.cache._TRANSLATION_CACHE_DB", tmp_path / "translation_cache.sqlite")

    # Clear FastAPI in-memory rate-limit counters between unit tests so cumulative
    # test requests from 127.0.0.1 never spill over into unrelated tests with 429.
    main_mod = sys.modules.get("app.main")
    if main_mod is not None:
        cur = getattr(getattr(main_mod, "app", None), "middleware_stack", None)
        while cur is not None:
            if hasattr(cur, "reset") and callable(cur.reset):
                cur.reset()
            cur = getattr(cur, "app", None)
    yield


@pytest.fixture
def fixtures_dir() -> Path:
    """Path to tests/fixtures (sample PDFs, recorded responses, golden runs)."""
    return _TESTS_DIR / "fixtures"
