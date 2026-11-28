"""Unit tests for the test infrastructure itself (W3-8)."""

from __future__ import annotations

import importlib
import socket

import pytest

from tests.conftest import NetworkBlockedError
from tests.fakes import FakeLLM


def test_outbound_network_is_blocked() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        with pytest.raises(NetworkBlockedError):
            sock.connect(("93.184.216.34", 80))


def test_loopback_is_allowed() -> None:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
            client.connect(server.getsockname())
    finally:
        server.close()


async def test_fake_llm_returns_queued_responses_in_order() -> None:
    llm = FakeLLM().queue("first", "second")
    assert await llm.ainvoke("a") == "first"
    assert await llm.ainvoke("b") == "second"
    assert llm.call_count == 2
    with pytest.raises(AssertionError):
        await llm.ainvoke("c")


async def test_fake_llm_can_raise() -> None:
    llm = FakeLLM().queue(TimeoutError("boom"))
    with pytest.raises(TimeoutError):
        await llm.ainvoke("x")


@pytest.mark.parametrize(
    "module",
    [
        "app.config",
        "app.models.schemas",
        "app.models.budget",
        "app.graph.state",
        "app.graph.edges",
        "app.guardrails.citation_guard",
        "app.guardrails.content_safety",
        "app.guardrails.quality_gate",
    ],
)
def test_core_modules_import_without_network(module: str) -> None:
    importlib.import_module(module)
