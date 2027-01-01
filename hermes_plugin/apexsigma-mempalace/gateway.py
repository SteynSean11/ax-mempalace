"""ApexSigma Gateway transport and response-envelope validation.

The only outbound path is the configured ``mcp_servers.apexsigma-gateway`` MCP
endpoint, calling its ``serve`` tool. Nothing here knows about the Hub URL, a
local palace, Chroma or PostgreSQL.
"""

from __future__ import annotations

import json
import socket
import threading
import urllib.error
import urllib.request
from typing import Any, Callable, Optional

from .schemas import CANONICAL_HUB_SERVER_ID, GATEWAY_SERVER_ID

MCP_PROTOCOL_VERSION = "2025-03-26"
SERVE_TOOL = "serve"
SEARCH_TOOL = "mempalace_search"
ADD_TOOL = "mempalace_add_drawer"
GET_TOOL = "mempalace_get_drawer"
DELETE_TOOL = "mempalace_delete_drawer"

FAILURE_CLASSES = (
    "auth",
    "timeout",
    "mcp_error",
    "malformed",
    "server_mismatch",
    "http_error",
    "transport",
)


class GatewayError(Exception):
    """Transport or envelope failure. Messages never include credentials or drawer content."""

    def __init__(self, failure_class: str, detail: str = "") -> None:
        if failure_class not in FAILURE_CLASSES:
            failure_class = "transport"
        self.failure_class = failure_class
        super().__init__(f"{failure_class}: {detail}" if detail else failure_class)


def _inner_object(outer: Any, *, server: str = CANONICAL_HUB_SERVER_ID) -> dict[str, Any]:
    """Validate the Gateway serve envelope and return the decoded Hub payload."""
    if not isinstance(outer, dict):
        raise GatewayError("malformed", "envelope is not an object")
    if "success" not in outer:
        raise GatewayError("malformed", "missing success")
    if outer.get("success") is not True:
        raise GatewayError("mcp_error", "gateway success is false")
    if outer.get("server") != server:
        raise GatewayError("server_mismatch")
    result = outer.get("result")
    if not isinstance(result, dict) or "is_error" not in result:
        raise GatewayError("malformed", "missing result")
    if result.get("is_error") is True:
        raise GatewayError("mcp_error", "tool result is_error")
    if result.get("is_error") is not False:
        raise GatewayError("malformed", "result.is_error is not a boolean")
    content = result.get("content")
    if not isinstance(content, list) or not content:
        raise GatewayError("malformed", "missing result.content")
    first = content[0]
    if (
        not isinstance(first, dict)
        or first.get("type") != "text"
        or not isinstance(first.get("text"), str)
    ):
        raise GatewayError("malformed", "result.content[0] is not text")
    try:
        payload = json.loads(first["text"])
    except (TypeError, ValueError):
        raise GatewayError("malformed", "result.content[0].text is not JSON") from None
    if not isinstance(payload, dict):
        raise GatewayError("malformed", "inner payload is not an object")
    return payload


def validate_envelope(outer: Any, *, server: str = CANONICAL_HUB_SERVER_ID) -> list[dict[str, Any]]:
    """Validate the Gateway serve envelope and return the inner result rows."""
    payload = _inner_object(outer, server=server)
    if payload.get("error"):
        raise GatewayError("mcp_error", "hub returned an error payload")
    rows = payload.get("results")
    if not isinstance(rows, list):
        raise GatewayError("malformed", "inner payload has no results list")
    return [row for row in rows if isinstance(row, dict)]


class GatewayClient:
    """Calls MemPalace only through Gateway ``serve`` dispatcher tools."""

    def __init__(self, transport: Any, *, server: str = CANONICAL_HUB_SERVER_ID) -> None:
        self._transport = transport
        self._server = server

    def _serve(self, tool_name: str, params: dict[str, Any], timeout_ms: int) -> dict[str, Any]:
        arguments = {"tool_name": tool_name, "params": params}
        timeout_s = max(0.001, timeout_ms / 1000.0)
        try:
            outer = self._transport.call(SERVE_TOOL, arguments, timeout_s)
        except GatewayError:
            raise
        except (TimeoutError, socket.timeout):
            raise GatewayError("timeout") from None
        except Exception:
            raise GatewayError("transport") from None
        return _inner_object(outer, server=self._server)

    def search(
        self,
        *,
        query: str,
        wing: str,
        limit: int,
        timeout_ms: int,
        source_file: str = "",
    ) -> list[dict[str, Any]]:
        """Return validated rows for one explicitly scoped wing."""
        params: dict[str, Any] = {"query": query, "wing": wing, "limit": limit}
        if source_file:
            params["source_file"] = source_file
        arguments = {"tool_name": SEARCH_TOOL, "params": params}
        timeout_s = max(0.001, timeout_ms / 1000.0)
        try:
            outer = self._transport.call(SERVE_TOOL, arguments, timeout_s)
        except GatewayError:
            raise
        except (TimeoutError, socket.timeout):
            raise GatewayError("timeout") from None
        except Exception:
            raise GatewayError("transport") from None
        return validate_envelope(outer, server=self._server)

    def add_drawer(
        self,
        *,
        wing: str,
        room: str,
        content: str,
        source_file: str,
        timeout_ms: int,
    ) -> dict[str, Any]:
        params = {
            "wing": wing,
            "room": room,
            "content": content,
            "source_file": source_file,
            "added_by": "apexsigma-mempalace",
        }
        return self._serve(ADD_TOOL, params, timeout_ms)

    def get_drawer(self, *, drawer_id: str, timeout_ms: int) -> dict[str, Any]:
        return self._serve(GET_TOOL, {"drawer_id": drawer_id}, timeout_ms)

    def delete_drawer(self, *, drawer_id: str, timeout_ms: int) -> dict[str, Any]:
        return self._serve(DELETE_TOOL, {"drawer_id": drawer_id}, timeout_ms)


def _header(headers: Any, name: str) -> Optional[str]:
    if not isinstance(headers, dict):
        return None
    wanted = name.lower()
    for key, value in headers.items():
        if str(key).lower() == wanted:
            return str(value)
    return None


def _default_post(url: str, headers: dict[str, str], body: bytes, timeout_s: float):
    """POST with urllib; HTTP errors come back as (status, headers, body), never raised."""
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            return response.status, dict(response.headers.items()), response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers.items()) if exc.headers else {}, exc.read()


class McpHttpTransport:
    """Minimal MCP Streamable-HTTP client for the Gateway ``serve`` tool.

    ``post`` is injectable for tests: (url, headers, body, timeout_s) ->
    (status, response_headers, response_body).
    """

    def __init__(
        self,
        url: str,
        headers: Optional[dict[str, str]] = None,
        *,
        post: Optional[Callable[..., tuple[int, dict[str, str], bytes]]] = None,
    ) -> None:
        self._url = url
        self._headers = {str(k): str(v) for k, v in (headers or {}).items()}
        self._post = post or _default_post
        self._lock = threading.RLock()
        self._session_id: Optional[str] = None
        self._initialized = False
        self._next_id = 0

    def call(self, tool_name: str, arguments: dict[str, Any], timeout_s: float) -> Any:
        """Invoke one Gateway tool and return the parsed gateway envelope object."""
        with self._lock:
            if not self._initialized:
                self._initialize(timeout_s)
                self._initialized = True
            result, _ = self._send(
                "tools/call", {"name": tool_name, "arguments": arguments}, timeout_s
            )
        return self._unwrap_tool_result(result)

    # -- MCP plumbing --------------------------------------------------------

    def _initialize(self, timeout_s: float) -> None:
        result, headers = self._send(
            "initialize",
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "apexsigma-mempalace", "version": "0.1.0"},
            },
            timeout_s,
        )
        if not isinstance(result, dict):
            raise GatewayError("malformed", "initialize result is not an object")
        session_id = _header(headers, "Mcp-Session-Id")
        if session_id:
            self._session_id = session_id
        self._send("notifications/initialized", {}, timeout_s, notification=True)

    def _send(
        self, method: str, params: dict[str, Any], timeout_s: float, *, notification: bool = False
    ):
        payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method, "params": params}
        expect_id: Optional[int] = None
        if not notification:
            self._next_id += 1
            expect_id = self._next_id
            payload["id"] = expect_id
        request_headers = {
            **self._headers,
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self._session_id:
            request_headers["Mcp-Session-Id"] = self._session_id
            request_headers["MCP-Protocol-Version"] = MCP_PROTOCOL_VERSION
        try:
            status, response_headers, body = self._post(
                self._url, request_headers, json.dumps(payload).encode("utf-8"), timeout_s
            )
        except GatewayError:
            raise
        except (TimeoutError, socket.timeout):
            raise GatewayError("timeout") from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise GatewayError("timeout") from None
            raise GatewayError("transport") from None
        except Exception:
            raise GatewayError("transport") from None

        if status in (401, 403):
            raise GatewayError("auth", f"HTTP {status}")
        if status >= 400:
            raise GatewayError("http_error", f"HTTP {status}")
        if notification:
            return None, response_headers
        if not body:
            raise GatewayError("malformed", "empty response body")
        message = _parse_rpc_body(body, response_headers, expect_id)
        if "error" in message:
            raise GatewayError("mcp_error", "JSON-RPC error")
        return message.get("result"), response_headers

    @staticmethod
    def _unwrap_tool_result(result: Any) -> Any:
        if not isinstance(result, dict):
            raise GatewayError("malformed", "tools/call result is not an object")
        if result.get("isError") is True:
            raise GatewayError("mcp_error", "MCP tool call returned isError")
        content = result.get("content")
        if not isinstance(content, list) or not content:
            raise GatewayError("malformed", "tools/call result has no content")
        first = content[0]
        if (
            not isinstance(first, dict)
            or first.get("type") != "text"
            or not isinstance(first.get("text"), str)
        ):
            raise GatewayError("malformed", "tools/call content is not text")
        try:
            return json.loads(first["text"])
        except (TypeError, ValueError):
            raise GatewayError("malformed", "gateway envelope text is not JSON") from None


def _parse_rpc_body(body: bytes, headers: Any, expect_id: Optional[int]) -> dict[str, Any]:
    text = body.decode("utf-8", "replace")
    content_type = (_header(headers, "Content-Type") or "").lower()
    if "text/event-stream" in content_type or text.lstrip().startswith(("event:", "data:")):
        messages: list[dict[str, Any]] = []
        for block in text.replace("\r\n", "\n").split("\n\n"):
            data = "\n".join(
                line[5:].strip() for line in block.splitlines() if line.startswith("data:")
            )
            if not data:
                continue
            try:
                parsed = json.loads(data)
            except ValueError:
                raise GatewayError("malformed", "SSE frame is not JSON") from None
            if isinstance(parsed, dict):
                messages.append(parsed)
        for message in messages:
            if expect_id is None or message.get("id") == expect_id:
                return message
        raise GatewayError("malformed", "no matching JSON-RPC response in SSE stream")
    try:
        message = json.loads(text)
    except ValueError:
        raise GatewayError("malformed", "response body is not JSON") from None
    if not isinstance(message, dict):
        raise GatewayError("malformed", "JSON-RPC response is not an object")
    return message


__all__ = [
    "ADD_TOOL",
    "CANONICAL_HUB_SERVER_ID",
    "DELETE_TOOL",
    "GATEWAY_SERVER_ID",
    "GET_TOOL",
    "FAILURE_CLASSES",
    "GatewayClient",
    "GatewayError",
    "McpHttpTransport",
    "SEARCH_TOOL",
    "SERVE_TOOL",
    "validate_envelope",
]
