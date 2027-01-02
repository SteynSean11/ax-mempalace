"""Run under the pinned Hermes Python in a clean environment. Loopback fixtures only."""

import json
import os
import shutil
import sys
import tempfile
import threading
from types import SimpleNamespace
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer

if not __debug__ or __name__ != "__main__" or sys.argv[1:] not in (["host"], ["in_process"]):
    raise SystemExit("Run route_smoke.py host or route_smoke.py in_process")

sandbox = tempfile.TemporaryDirectory()
root = Path(sandbox.name)
os.environ.update(HOME=str(root), HERMES_HOME=str(root / ".hermes"))
home = Path(os.environ["HERMES_HOME"])
plugin_id = "apexsigma-mempalace"
shutil.copytree(
    Path(__file__).resolve().parents[1] / plugin_id,
    home / "plugins" / plugin_id,
    ignore=shutil.ignore_patterns("__pycache__"),
)
calls = []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        calls.append(req["method"])
        result = {}
        if req["method"] == "tools/call":
            assert req["params"]["name"] == "serve"
            args = req["params"]["arguments"]
            assert (
                args["tool_name"] == "mempalace_search"
                and args["params"]["wing"] == "hermes-memory-tyr"
            )

            def wrap(v):
                return {"is_error": False, "content": [{"type": "text", "text": json.dumps(v)}]}

            result = wrap(
                {
                    "success": True,
                    "server": "apexsigma_mempalace_hub",
                    "tool_name": "mempalace_search",
                    "result": wrap(
                        {"results": [{"wing": "hermes-memory-tyr", "text": "FIXTURE-TN003-MARKER"}]}
                    ),
                }
            )
        body = json.dumps({"jsonrpc": "2.0", "id": req.get("id"), "result": result}).encode()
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
                            "wing": "hermes-memory-tyr",
                            "allowed_read_wings": ["hermes-memory-tyr"],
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


def exercise():
    from plugins.memory import load_memory_provider
    from hermes_cli.middleware import apply_llm_request_middleware
    from agent.memory_manager import MemoryManager
    from hermes_cli.plugins import get_plugin_manager
    from agent.turn_context import _memory_turn_start_and_prefetch

    p = load_memory_provider(plugin_id)
    assert p is not None and p.is_available(), getattr(p, "unavailable_reason", lambda: "missing")()
    m = MemoryManager()
    m.add_provider(p)
    m.initialize_all("s", hermes_home=str(home))
    print("registered", sys.argv[1], type(p).__name__, list(get_plugin_manager()._middleware))
    for i, model, provider, endpoint in (
        (1, "claude-sonnet-4-5", "anthropic", "https://api.anthropic.com"),
        (2, "gpt-4o", "openai", "https://api.openai.com/v1"),
    ):
        query = "What decision was recorded for the pilot?"
        agent = SimpleNamespace(_memory_manager=m, _user_turn_count=i, model=model, session_id="s")
        assert _memory_turn_start_and_prefetch(agent, query, None, "") == ""
        request = {"model": model, "messages": [{"role": "user", "content": query}]}
        for dest, url, expected in [
            ("other", endpoint, False),
            (provider, endpoint, True),
            (provider, "https://example.invalid/v1", False),
        ]:
            result = apply_llm_request_middleware(
                request,
                turn_id=f"turn-{i}",
                session_id="s",
                provider=dest,
                base_url=url,
                model=model,
                api_call_count=1,
            )
            hit = "FIXTURE-TN003-MARKER" in str(result.payload)
            print(model, dest, "expected", expected, "hit", hit, "calls", calls)
            assert hit == expected and "FIXTURE-TN003-MARKER" not in str(request)
    assert calls.count("tools/call") == 2
    p.shutdown()
    host = getattr(get_plugin_manager(), "_plugin_host_instance", None)
    if host:
        host.shutdown()


try:
    exercise()
finally:
    http.shutdown()
    http.server_close()
    sandbox.cleanup()
