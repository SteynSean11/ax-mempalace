"""AT-02/AT-03: Gateway-only transport and envelope classification."""

from __future__ import annotations

import json
import socket
import unittest

from _support import (
    FakeTransport,
    GatewayClient,
    GatewayError,
    McpHttpTransport,
    envelope,
    row,
    validate_envelope,
)


class EnvelopeValidationTests(unittest.TestCase):
    def test_valid_envelope_returns_rows(self):
        rows = [row("hermes-memory-tyr", "content", row_id="d1")]
        self.assertEqual(validate_envelope(envelope(rows)), rows)

    def test_server_mismatch_is_rejected(self):
        with self.assertRaises(GatewayError) as caught:
            validate_envelope(envelope([], server="apexsigma_mempalace_hub_other"))
        self.assertEqual(caught.exception.failure_class, "server_mismatch")

    def test_mcp_errors_are_classified(self):
        cases = [
            envelope([], is_error=True),
            envelope([], success=False),
            envelope([], inner=json.dumps({"error": "hub unavailable"})),
        ]
        for outer in cases:
            with self.subTest(outer=outer):
                with self.assertRaises(GatewayError) as caught:
                    validate_envelope(outer)
                self.assertEqual(caught.exception.failure_class, "mcp_error")

    def test_malformed_envelopes_are_classified(self):
        cases = [
            "not-an-object",
            {"server": "apexsigma_mempalace_hub", "result": {}},
            {"success": True, "server": "apexsigma_mempalace_hub"},
            {
                "success": True,
                "server": "apexsigma_mempalace_hub",
                "result": {"is_error": False, "content": []},
            },
            {
                "success": True,
                "server": "apexsigma_mempalace_hub",
                "result": {"is_error": False, "content": [{"type": "image", "text": "{}"}]},
            },
            envelope([], inner="not-json"),
            envelope([], inner=json.dumps({"other": []})),
            envelope([], inner=json.dumps(["not", "an", "object"])),
        ]
        for outer in cases:
            with self.subTest(outer=outer):
                with self.assertRaises(GatewayError) as caught:
                    validate_envelope(outer)
                self.assertEqual(caught.exception.failure_class, "malformed")


class GatewayClientTests(unittest.TestCase):
    def test_client_uses_serve_and_explicit_wing(self):
        transport = FakeTransport(envelope([row("hermes-memory-tyr", "hello", row_id="d1")]))
        client = GatewayClient(transport)
        rows = client.search(query="hello", wing="hermes-memory-tyr", limit=3, timeout_ms=2000)
        self.assertEqual(len(rows), 1)
        tool_name, arguments, timeout_s = transport.calls[0]
        self.assertEqual(tool_name, "serve")
        self.assertEqual(timeout_s, 2.0)
        self.assertEqual(arguments["tool_name"], "mempalace_search")
        self.assertEqual(
            arguments["params"], {"query": "hello", "wing": "hermes-memory-tyr", "limit": 3}
        )
        self.assertNotIn("wing", arguments)  # no unscoped direct search

    def test_client_maps_transport_timeout(self):
        transport = FakeTransport(TimeoutError("slow"))
        with self.assertRaises(GatewayError) as caught:
            GatewayClient(transport).search(
                query="q", wing="hermes-memory-tyr", limit=1, timeout_ms=10
            )
        self.assertEqual(caught.exception.failure_class, "timeout")

    def test_client_does_not_swallow_gateway_error(self):
        transport = FakeTransport(GatewayError("auth", "HTTP 401"))
        with self.assertRaises(GatewayError) as caught:
            GatewayClient(transport).search(
                query="q", wing="hermes-memory-tyr", limit=1, timeout_ms=10
            )
        self.assertEqual(caught.exception.failure_class, "auth")

    def test_error_is_not_reported_as_success(self):
        transport = FakeTransport(envelope([], is_error=True))
        with self.assertRaises(GatewayError) as caught:
            GatewayClient(transport).search(
                query="q", wing="hermes-memory-tyr", limit=1, timeout_ms=10
            )
        self.assertEqual(caught.exception.failure_class, "mcp_error")


def _rpc_reply(message, result):
    return json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}).encode("utf-8")


class HttpTransportTests(unittest.TestCase):
    SECRET = "SENTINEL-SECRET-DO-NOT-LEAK"

    def _session_transport(
        self, calls, *, tool_error=None, response_content_type="application/json"
    ):
        def post(url, headers, body, timeout_s):
            message = json.loads(body)
            calls.append((message, dict(headers)))
            if message["method"] == "initialize":
                return (
                    200,
                    {"Content-Type": "application/json", "Mcp-Session-Id": "session-123"},
                    _rpc_reply(message, {"protocolVersion": "2025-03-26", "capabilities": {}}),
                )
            if message["method"] == "notifications/initialized":
                return 202, {}, b""
            if message["method"] == "tools/call":
                if tool_error is not None:
                    return (
                        200,
                        {"Content-Type": "application/json"},
                        _rpc_reply(message, {"isError": True}),
                    )
                inner = json.dumps(envelope([row("hermes-memory-tyr", "ok", row_id="d1")]))
                result = {"isError": False, "content": [{"type": "text", "text": inner}]}
                payload = _rpc_reply(message, result)
                if response_content_type == "text/event-stream":
                    payload = b"event: message\ndata: " + payload + b"\n\n"
                return 200, {"Content-Type": response_content_type}, payload
            raise AssertionError(f"unexpected MCP method {message['method']}")

        return McpHttpTransport(
            "http://127.0.0.1:8787/mcp",
            {"Authorization": f"Bearer {self.SECRET}"},
            post=post,
        )

    def test_http_transport_handshakes_and_calls_serve_only(self):
        calls = []
        transport = self._session_transport(calls)
        outer = transport.call(
            "serve",
            {
                "tool_name": "mempalace_search",
                "params": {"query": "q", "wing": "hermes-memory-tyr"},
            },
            2.0,
        )
        self.assertEqual(outer["server"], "apexsigma_mempalace_hub")
        self.assertEqual(
            [m["method"] for m, _ in calls],
            ["initialize", "notifications/initialized", "tools/call"],
        )
        tools_call, headers = calls[-1]
        self.assertEqual(tools_call["params"]["name"], "serve")
        self.assertEqual(tools_call["params"]["arguments"]["tool_name"], "mempalace_search")
        self.assertEqual(headers.get("Mcp-Session-Id"), "session-123")
        self.assertIn("Authorization", headers)

    def test_sse_response_is_parsed(self):
        calls = []
        transport = self._session_transport(calls, response_content_type="text/event-stream")
        outer = transport.call("serve", {"tool_name": "mempalace_search", "params": {}}, 2.0)
        self.assertTrue(outer["success"])

    def test_401_is_auth_failure_without_retry_or_secret_leak(self):
        posts = []

        def post(url, headers, body, timeout_s):
            posts.append(dict(headers))
            return 401, {}, b'{"error": "unauthorized"}'

        transport = McpHttpTransport(
            "http://127.0.0.1:8787/mcp", {"Authorization": f"Bearer {self.SECRET}"}, post=post
        )
        with self.assertRaises(GatewayError) as caught:
            transport.call("serve", {"tool_name": "mempalace_search", "params": {}}, 2.0)
        self.assertEqual(caught.exception.failure_class, "auth")
        self.assertEqual(len(posts), 1)  # no retry loop
        self.assertNotIn(self.SECRET, str(caught.exception))
        self.assertNotIn("Bearer", str(caught.exception))

    def test_403_is_auth_failure(self):
        def post(url, headers, body, timeout_s):
            return 403, {}, b""

        transport = McpHttpTransport(
            "http://127.0.0.1:8787/mcp", {"Authorization": "Bearer x"}, post=post
        )
        with self.assertRaises(GatewayError) as caught:
            transport.call("serve", {}, 1.0)
        self.assertEqual(caught.exception.failure_class, "auth")

    def test_timeout_is_classified(self):
        def post(url, headers, body, timeout_s):
            raise socket.timeout("timed out")

        transport = McpHttpTransport("http://127.0.0.1:8787/mcp", {}, post=post)
        with self.assertRaises(GatewayError) as caught:
            transport.call("serve", {}, 1.0)
        self.assertEqual(caught.exception.failure_class, "timeout")

    def test_mcp_tool_error_is_classified(self):
        calls = []
        transport = self._session_transport(calls, tool_error=True)
        with self.assertRaises(GatewayError) as caught:
            transport.call("serve", {"tool_name": "mempalace_search", "params": {}}, 2.0)
        self.assertEqual(caught.exception.failure_class, "mcp_error")

    def test_malformed_gateway_text_is_classified(self):
        calls = []

        def post(url, headers, body, timeout_s):
            message = json.loads(body)
            calls.append(message)
            if message["method"] == "initialize":
                return 200, {"Content-Type": "application/json"}, _rpc_reply(message, {})
            if message["method"] == "notifications/initialized":
                return 202, {}, b""
            result = {"isError": False, "content": [{"type": "text", "text": "{not json"}]}
            return 200, {"Content-Type": "application/json"}, _rpc_reply(message, result)

        transport = McpHttpTransport("http://127.0.0.1:8787/mcp", {}, post=post)
        with self.assertRaises(GatewayError) as caught:
            transport.call("serve", {"tool_name": "mempalace_search", "params": {}}, 2.0)
        self.assertEqual(caught.exception.failure_class, "malformed")


if __name__ == "__main__":
    unittest.main()
