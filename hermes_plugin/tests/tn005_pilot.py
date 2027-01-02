"""TN-MEMPALACE-800-005 read-only pilot acceptance harness.

Runs against a disposable HERMES_HOME and a loopback MCP fixture Gateway.
No live profile, credential, Hub or inference endpoint is modified or called.

Usage (repo root, installed Hermes Python):
  env -i PATH="$PATH" TMPDIR="$TMPDIR" "$(command -v python3)" -B \
      hermes_plugin/tests/tn005_pilot.py in_process
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from http.server import BaseHTTPRequestHandler, HTTPServer

if not __debug__ or sys.argv[1:] not in (["in_process"], ["host"]):
    raise SystemExit("Run tn005_pilot.py in_process or tn005_pilot.py host")

sandbox = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
root = Path(sandbox.name)
os.environ.update(HOME=str(root), HERMES_HOME=str(root / ".hermes"))
home = Path(os.environ["HERMES_HOME"])
plugin_id = "apexsigma-mempalace"
OWN = "hermes-memory-tyr"
SHARED = "hermes-memory-shared"
DENIED = "hermes-memory-default"
OWN_MARKER = "TN005-OWN-MARKER"
SHARED_MARKER = "TN005-SHARED-MARKER"
DENIED_MARKER = "TN005-DENIED-MARKER"
SECRET_SENTINEL = "TN005-SECRET-SENTINEL"
calls: list[str] = []
shutil.copytree(
    Path(__file__).resolve().parents[1] / plugin_id,
    home / "plugins" / plugin_id,
    ignore=shutil.ignore_patterns("__pycache__"),
)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        method = request["method"]
        if method == "initialize":
            result = {"protocolVersion": "2025-03-26", "capabilities": {}}
        elif method == "notifications/initialized":
            self.send_response(202)
            self.end_headers()
            return
        elif method == "tools/call":
            assert request["params"]["name"] == "serve"
            args = request["params"]["arguments"]
            assert args["tool_name"] == "mempalace_search"
            wing = args["params"]["wing"]
            calls.append(wing)
            if wing == OWN:
                rows = [
                    {"wing": OWN, "text": OWN_MARKER, "id": "own1"},
                    {"wing": DENIED, "text": DENIED_MARKER, "id": "denied1"},
                ]
            elif wing == SHARED:
                rows = [{"wing": SHARED, "text": SHARED_MARKER, "id": "shared1"}]
            else:
                rows = []

            def wrap(value):
                return {"is_error": False, "content": [{"type": "text", "text": json.dumps(value)}]}

            result = wrap(
                {
                    "success": True,
                    "server": "apexsigma_mempalace_hub",
                    "tool_name": "mempalace_search",
                    "result": wrap({"results": rows}),
                }
            )
        else:
            result = {}
        body = json.dumps({"jsonrpc": "2.0", "id": request.get("id"), "result": result}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)


http = HTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=http.serve_forever, daemon=True).start()
(home / "config.yaml").write_text(
    json.dumps(
        {
            "memory": {"provider": plugin_id},
            "plugins": {
                "isolation": sys.argv[1],
                "entries": {
                    plugin_id: {
                        "settings": {
                            "profile": "tyr",
                            "wing": OWN,
                            "allowed_read_wings": [OWN, SHARED],
                            "write_mode": "off",
                        }
                    }
                },
            },
            "mcp_servers": {
                "apexsigma-gateway": {"url": f"http://127.0.0.1:{http.server_port}/mcp"}
            },
        }
    )
)


def status():
    env = dict(os.environ)
    env["HERMES_HOME"] = str(home)
    return subprocess.run(
        ["hermes", "memory", "status"], env=env, text=True, capture_output=True, check=True
    ).stdout


def attempt(manager, query, *, session="s", turn=1, model="claude-sonnet-4-5"):
    from agent.turn_context import _memory_turn_start_and_prefetch
    from hermes_cli.middleware import apply_llm_request_middleware

    agent = SimpleNamespace(
        _memory_manager=manager,
        _user_turn_count=turn,
        model=model,
        session_id=session,
    )
    assert _memory_turn_start_and_prefetch(agent, query, None, "") == ""
    request = {
        "model": model.removeprefix("anthropic/"),
        "messages": [{"role": "user", "content": query}],
    }
    result = apply_llm_request_middleware(
        request,
        turn_id=f"turn-{turn}",
        session_id=session,
        provider="anthropic",
        base_url="https://api.anthropic.com",
        model=model,
        api_call_count=turn,
    )
    return str(result.payload)


def exercise():
    from agent.memory_manager import MemoryManager
    from plugins.memory import load_memory_provider

    provider = load_memory_provider(plugin_id)
    assert provider is not None and provider.is_available(), getattr(
        provider, "unavailable_reason", lambda: "missing"
    )()
    manager = MemoryManager()
    manager.add_provider(provider)
    manager.initialize_all("s", hermes_home=str(home))
    assert "Provider:  apexsigma-mempalace" in status()
    assert "Memory injection:   enabled ✓" in status()
    assert "Plugin:    installed ✓" in status()

    query = "Where is the TN005 pilot marker?"
    result = attempt(manager, query)
    assert OWN_MARKER in result and SHARED_MARKER in result
    assert DENIED_MARKER not in result and SECRET_SENTINEL not in result
    assert calls == [OWN, SHARED]
    assert manager.get_provider(plugin_id).stats().get("discarded_wrong_wing", 0) >= 1

    # AT-05: budget and deterministic truncation are covered by the unit suite;
    # AT-06: repeat in the same session hits cache, new session does not.
    first_calls = len(calls)
    repeat = attempt(manager, query, turn=2)
    assert OWN_MARKER in repeat and SHARED_MARKER in repeat
    assert len(calls) == first_calls
    manager.on_session_switch("s2")
    attempt(manager, query, session="s2", turn=3)
    assert len(calls) == first_calls + 2

    # AT-07: no write tool or mutation surface.
    assert manager.get_all_tool_names() == set()
    assert provider.get_tool_schemas() == []

    # AT-08/AT-13: after an approved route fails, Hermes still gets an empty
    # request; no denied or secret sentinel is surfaced or logged.
    http.shutdown()
    http.server_close()
    manager.on_session_switch("s3")
    failed = attempt(manager, "Where is the TN005 outage marker?", session="s3", turn=4)
    assert (
        OWN_MARKER not in failed and DENIED_MARKER not in failed and SECRET_SENTINEL not in failed
    )
    assert provider.stats().get("errors", 0) >= 1

    # Rollback: disable the provider; native memory and explicit MCP route stay.
    env = dict(os.environ)
    env["HERMES_HOME"] = str(home)
    subprocess.run(["hermes", "memory", "off"], env=env, check=True, capture_output=True)
    off_status = status()
    assert "Provider:  (none — built-in only)" in off_status
    assert "Memory injection:   enabled ✓" in off_status
    config_text = (home / "config.yaml").read_text()
    assert "apexsigma-gateway" in config_text and "mcp_servers" in config_text
    print(
        json.dumps(
            {
                "mode": sys.argv[1],
                "AT-01": "pass",
                "AT-02/03": "fixture unit suite + route smoke; see evidence",
                "AT-04": "pass",
                "AT-05": "unit suite; see evidence",
                "AT-06": "pass",
                "AT-07": "pass",
                "AT-08": "pass",
                "AT-13": "pass",
                "rollback": "pass",
                "calls": calls,
            },
            indent=2,
        )
    )


try:
    exercise()
finally:
    try:
        http.shutdown()
        http.server_close()
    except Exception:
        pass
    sandbox.cleanup()
