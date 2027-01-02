"""Shared fixtures for the apexsigma-mempalace plugin tests (no live services)."""

from __future__ import annotations

import copy
import importlib
import importlib.util
import json
import os
import sys
from pathlib import Path


def _ensure_hermes_on_path() -> None:
    try:
        import agent.memory_provider  # noqa: F401

        return
    except ImportError:
        pass
    for candidate in (
        os.environ.get("HERMES_AGENT_DIR"),
        str(Path.home() / ".hermes" / "hermes-agent"),
    ):
        if candidate and (Path(candidate) / "agent" / "memory_provider.py").is_file():
            sys.path.insert(0, candidate)
            return
    raise RuntimeError("Hermes agent package not found; set HERMES_AGENT_DIR")


_ensure_hermes_on_path()

PLUGIN_DIR = Path(__file__).resolve().parents[1]
if "apexsigma_mempalace" not in sys.modules:
    _spec = importlib.util.spec_from_file_location(
        "apexsigma_mempalace",
        PLUGIN_DIR / "__init__.py",
        submodule_search_locations=[str(PLUGIN_DIR)],
    )
    _pkg = importlib.util.module_from_spec(_spec)
    sys.modules["apexsigma_mempalace"] = _pkg
    _spec.loader.exec_module(_pkg)

schemas = importlib.import_module("apexsigma_mempalace.schemas")
gateway = importlib.import_module("apexsigma_mempalace.gateway")
provider_mod = importlib.import_module("apexsigma_mempalace.provider")
package = sys.modules["apexsigma_mempalace"]

Provider = provider_mod.Provider
GatewayClient = gateway.GatewayClient
GatewayError = gateway.GatewayError
McpHttpTransport = gateway.McpHttpTransport
validate_envelope = gateway.validate_envelope
CANONICAL_HUB_SERVER_ID = schemas.CANONICAL_HUB_SERVER_ID

SETTINGS = {
    "profile": "tyr",
    "wing": "hermes-memory-tyr",
    "allowed_read_wings": ["hermes-memory-tyr", "hermes-memory-shared"],
    "write_mode": "off",
    "prefetch": {"max_results": 3, "max_chars": 1500, "timeout_ms": 2000},
}
APPROVED_MODEL = "claude-sonnet-4-5"


class FakeTransport:
    """Scripted Gateway transport; records every call and never touches the network."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls: list[tuple[str, dict, float]] = []

    def call(self, tool_name, arguments, timeout_s):
        self.calls.append((tool_name, copy.deepcopy(arguments), timeout_s))
        if not self.responses:
            raise AssertionError("unexpected Gateway transport call")
        item = self.responses.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


def envelope(rows, *, server=CANONICAL_HUB_SERVER_ID, success=True, is_error=False, inner=None):
    if inner is None:
        inner = json.dumps({"results": rows})
    return {
        "success": success,
        "tool_name": "mempalace_search",
        "server": server,
        "result": {"is_error": is_error, "content": [{"type": "text", "text": inner}]},
    }


def make_provider(transport, settings=None, *, session_id="sess-1", model=APPROVED_MODEL):
    provider = Provider(
        settings=copy.deepcopy(settings if settings is not None else SETTINGS), transport=transport
    )
    provider.initialize(session_id, hermes_home="/nonexistent")
    provider.on_turn_start(1, "turn", model=model)
    return provider


def attempt(
    instance,
    query,
    *,
    session_id="sess-1",
    turn_id="turn-1",
    model=APPROVED_MODEL,
    provider="anthropic",
    base_url="https://api.anthropic.com",
    request=None,
):
    if request is None:
        request = {
            "model": model.removeprefix(provider + "/"),
            "messages": [{"role": "user", "content": query}],
        }
    return instance.inject_request(
        request=request,
        model=model,
        provider=provider,
        base_url=base_url,
        session_id=session_id,
        turn_id=turn_id,
    )


def recall(instance, query, *, session_id="sess-1", model=APPROVED_MODEL):
    assert instance.prefetch(query, session_id=session_id) == ""
    change = attempt(instance, query, session_id=session_id, model=model)
    if not change:
        return ""
    return (
        change["request"]["messages"][-1]["content"]
        .split("\n\n", 1)[1]
        .split("\n</memory-context>")[0]
    )


def row(wing, text, *, row_id=None, source="note.md", created="2026-01-01"):
    item = {"wing": wing, "text": text, "source_file": source, "created_at": created}
    if row_id is not None:
        item["id"] = row_id
    return item
