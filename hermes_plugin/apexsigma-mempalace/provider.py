"""Read-only Hermes memory provider for MemPalace via the ApexSigma Gateway."""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from collections import Counter
from typing import Any, Optional

from agent.memory_context import build_memory_context_block
from agent.memory_provider import (
    MemoryProvider,
    RecallStatus,
    is_trivial_prompt,
    spawn_context_thread,
)

from .gateway import GatewayClient, GatewayError, McpHttpTransport
from .schemas import (
    DEFAULT_CACHE_TTL_S,
    GATEWAY_SERVER_ID,
    PROVIDER_ID,
    Settings,
    SettingsError,
    model_allowed,
    parse_settings,
)

logger = logging.getLogger("apexsigma_mempalace")

_MAX_CACHE_ENTRIES = 64
_MAX_QUERY_CHARS = 250


def _nested(config: dict[str, Any], path: tuple[str, ...]) -> Any:
    node: Any = config
    for key in path:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def _normalize_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())


def _truncate(text: str, limit: int) -> str:
    """Cut at a word boundary and include the ellipsis inside *limit*."""
    if limit <= 0:
        return ""
    if len(text) <= limit:
        return text
    if limit == 1:
        return "…"
    head = text[: limit - 1]
    space = head.rfind(" ")
    if space >= max(1, (limit - 1) // 2):
        head = head[:space]
    return head.rstrip() + "…"


def _row_key(row: dict[str, Any]) -> tuple[str, ...]:
    explicit = row.get("id") or row.get("drawer_id")
    if isinstance(explicit, (str, int)) and str(explicit).strip():
        return ("id", str(explicit))
    return (
        "fallback",
        str(row.get("wing", "")),
        str(row.get("source_file", "")),
        str(row.get("created_at", "")),
        _normalize_text(row.get("text") or row.get("content"))[:120],
    )


class Provider(MemoryProvider):
    """Scoped, budgeted, read-only recall. No writes and no provider tools."""

    def __init__(self, *, settings: Any = None, transport: Any = None) -> None:
        self._settings_override = settings
        self._transport_override = transport
        self._settings: Optional[Settings] = None
        self._client: Optional[GatewayClient] = None
        self._resolved = False
        self._resolve_failed = False
        self._resolve_error = ""
        self._hermes_home: Optional[str] = None
        self._agent_context = "primary"
        self._session_id = ""
        self._model = ""
        self._pending: tuple[str, str, str] | None = None
        self._request_turn = ""
        self._registration = None
        self._busy = threading.Lock()
        self._last_status: Optional[RecallStatus] = None
        self._cache: dict[tuple[str, ...], tuple[float, str, int]] = {}
        self._lock = threading.RLock()
        self._stats: Counter[str] = Counter()

    # -- MemoryProvider contract ---------------------------------------------

    @property
    def name(self) -> str:
        return PROVIDER_ID

    def is_available(self) -> bool:
        return self._resolve()

    def unavailable_reason(self) -> str:
        return self._resolve_error

    def initialize(self, session_id: str, **kwargs) -> None:
        home = kwargs.get("hermes_home")
        self._hermes_home = str(home) if home else None
        self._agent_context = str(kwargs.get("agent_context") or "primary")
        self._session_id = session_id or ""
        self._reset_turn()
        self._resolved = False
        self._resolve_failed = False
        self._resolve_error = ""
        self._client = None
        self._settings = None
        with self._lock:
            self._cache.clear()
        self._resolve()

    def system_prompt_block(self) -> str:
        return ""

    def prefetch(self, query: str, *, session_id: str = "") -> str:
        # Hermes replays prefetch text on fallback. Keep only the scrubbed question here.
        with self._lock:
            self._pending = None
            self._last_status = None
            if not session_id or session_id != self._session_id or self._agent_context != "primary":
                return ""
            if not self._model:
                self._stats["skipped_model"] += 1
            elif not query or is_trivial_prompt(query):
                self._stats["skipped_trivial"] += 1
            elif self._resolve():
                self._pending = (
                    self._model,
                    hashlib.sha256(query.encode()).hexdigest(),
                    _normalize_text(query)[:_MAX_QUERY_CHARS],
                )
        return ""

    def inject_request(
        self, *, request, session_id="", turn_id="", provider="", base_url="", model="", **kwargs
    ):
        """Decorate a fresh outbound request only, never the transcript or retry source."""
        with self._lock:
            pending, settings = self._pending, self._settings
            if not pending or not settings or session_id != self._session_id or not turn_id:
                return None
            if self._request_turn and self._request_turn != turn_id:
                return None
            self._request_turn = turn_id
            self._last_status = None
            if (
                not model_allowed(
                    model, settings.allowed_models, provider=provider, base_url=base_url
                )
                or model != pending[0]
            ):
                self._stats["skipped_model"] += 1
                return None
            if not isinstance(request, dict) or any(
                k in request for k in ("base_url", "api_base", "input", "provider")
            ):
                return None
            messages = request.get("messages")
            if (
                request.get("model") != model.removeprefix(provider + "/")
                or not isinstance(messages, list)
                or not messages
            ):
                return None
            last = messages[-1]
            if not isinstance(last, dict) or last.get("role") != "user":
                return None
            body = last.get("content")
            if not isinstance(body, str) or hashlib.sha256(body.encode()).hexdigest() != pending[1]:
                return None
            key = (session_id, provider, base_url, model, pending[1])
            cached = self._cache.get(key)
            if cached and time.monotonic() - cached[0] <= DEFAULT_CACHE_TTL_S:
                self._stats["cache_hits"] += 1
                context, count = cached[1:]
            else:
                cached = None
        if not cached:
            context, count = self._bounded_recall(settings, pending[2])
        with self._lock:
            if self._pending is not pending or self._request_turn != turn_id:
                return None
            if not cached:
                now = time.monotonic()
                self._prune_cache(now)
                self._cache[key] = (now, context, count)
            if not context:
                return None
            self._last_status = RecallStatus(provider_label=PROVIDER_ID, count=count)
            content = build_memory_context_block(context) + "\n\n" + body
            updated = [*messages[:-1], {**last, "content": content}]
            return {"source": PROVIDER_ID, "request": {**request, "messages": updated}}

    def _bounded_recall(self, settings: Settings, query: str) -> tuple[str, int]:
        # The manager's prefetch timeout does not cover request middleware.
        if not self._busy.acquire(blocking=False):
            return "", 0
        result = ("", 0)

        def run():
            nonlocal result
            try:
                result = self._recall(settings, query)
            except Exception as exc:
                self._stats["errors"] += 1
                logger.warning("apexsigma-mempalace recall error: %s", type(exc).__name__)
            finally:
                self._busy.release()

        try:
            worker = spawn_context_thread(run, name="apexsigma-recall")
            worker.start()
        except Exception:
            self._busy.release()
            return "", 0
        worker.join(settings.timeout_ms / 1000)
        if worker.is_alive():
            self._stats["error_timeout"] += 1
            return "", 0
        return result

    def recall_status(self) -> Optional[RecallStatus]:
        return self._last_status

    def queue_prefetch(self, query: str, *, session_id: str = "") -> None:
        """No Gateway lookup before route approval."""
        return None

    def sync_turn(self, user_content: str, assistant_content: str, **kwargs) -> None:
        """No-op: read-only pilot (write_mode=off)."""
        return None

    def on_turn_start(self, turn_number: int, message: str, **kwargs) -> None:
        self._reset_turn(kwargs.get("model"))

    def _reset_turn(self, model=None):
        with self._lock:
            self._pending = None
            self._request_turn = ""
            self._model = model if isinstance(model, str) else ""
            self._last_status = None

    def on_session_end(self, messages: list[dict[str, Any]]) -> None:
        self._reset_turn()

    def on_session_switch(self, new_session_id: str, **kwargs) -> None:
        self._reset_turn()
        self._session_id = new_session_id or ""
        with self._lock:
            self._cache.clear()
        self._last_status = None

    def on_pre_compress(self, messages: list[dict[str, Any]]) -> str:
        """No durable checkpoint claim."""
        return ""

    def on_memory_write(self, action: str, target: str, content: str, metadata=None) -> None:
        """No recursive mirroring in read-only mode."""
        return None

    def get_tool_schemas(self) -> list[dict[str, Any]]:
        """Read-only provider exposes no tools at all."""
        return []

    def handle_tool_call(self, tool_name: str, args: dict[str, Any], **kwargs) -> str:
        return json.dumps({"error": "apexsigma-mempalace is read-only and exposes no tools"})

    def backup_paths(self) -> list[str]:
        return []

    def shutdown(self) -> None:
        self._reset_turn()
        if self._registration is not None:
            self._registration.dispose()
            self._registration = None
        with self._lock:
            self._cache.clear()
        self._last_status = None

    # -- Introspection (tests / status) --------------------------------------

    def stats(self) -> dict[str, int]:
        return dict(self._stats)

    # -- Internal ------------------------------------------------------------

    def _load_config(self) -> dict[str, Any]:
        from hermes_cli.config_store import ConfigLayer, ConfigStore

        store = (
            ConfigStore.for_home(self._hermes_home) if self._hermes_home else ConfigStore.active()
        )
        config = store.read(ConfigLayer.MERGED, readonly=True)
        return config if isinstance(config, dict) else {}

    def _resolve(self) -> bool:
        if self._resolved:
            return True
        if self._resolve_failed:
            return False
        try:
            config: dict[str, Any] = {}
            if self._settings_override is None or self._transport_override is None:
                config = self._load_config()
            if isinstance(self._settings_override, Settings):
                settings = self._settings_override
            elif self._settings_override is not None:
                settings = parse_settings(self._settings_override)
            else:
                raw = _nested(config, ("plugins", "entries", PROVIDER_ID, "settings"))
                settings = parse_settings(raw)
            if self._transport_override is not None:
                transport = self._transport_override
            else:
                raw_server = _nested(config, ("mcp_servers", GATEWAY_SERVER_ID))
                if (
                    not isinstance(raw_server, dict)
                    or not isinstance(raw_server.get("url"), str)
                    or not raw_server["url"]
                ):
                    raise SettingsError("mcp_servers.apexsigma-gateway.url is not configured")
                # The merged config keeps ${VAR} templates. Resolve them through
                # Hermes' own MCP interpolation (profile secret scope), then fail
                # closed if anything is still unresolved rather than sending a
                # literal placeholder as a bearer token.
                from pathlib import Path
                from agent.secret_scope import (
                    build_profile_secret_scope,
                    reset_secret_scope,
                    set_secret_scope,
                )
                from tools.mcp.transport import _interpolate_env_vars, _require_rendered_remote

                scope_token = None
                try:
                    if self._hermes_home:
                        scope_token = set_secret_scope(
                            build_profile_secret_scope(Path(self._hermes_home)),
                            profile_home=self._hermes_home,
                        )
                    server = _require_rendered_remote(
                        GATEWAY_SERVER_ID, _interpolate_env_vars(raw_server)
                    )
                finally:
                    if scope_token is not None:
                        reset_secret_scope(scope_token)
                if (
                    not isinstance(server, dict)
                    or not isinstance(server.get("url"), str)
                    or not server["url"]
                ):
                    raise SettingsError("mcp_servers.apexsigma-gateway.url is not configured")
                url = server["url"]
                if not url.startswith(("http://", "https://")):
                    raise SettingsError("mcp_servers.apexsigma-gateway.url must be http(s)")
                headers = server.get("headers") or {}
                if not isinstance(headers, dict):
                    raise SettingsError("mcp_servers.apexsigma-gateway.headers must be a mapping")
                transport = McpHttpTransport(url, {str(k): str(v) for k, v in headers.items()})
            self._settings = settings
            self._client = GatewayClient(transport)
            self._resolved = True
            return True
        except SettingsError as exc:
            self._resolve_failed = True
            self._resolve_error = str(exc)
            return False
        except Exception as exc:
            self._resolve_failed = True
            self._resolve_error = f"configuration unavailable ({type(exc).__name__})"
            return False

    def _recall(self, settings: Settings, query: str) -> tuple[str, int]:
        self._stats["recalls"] += 1
        allowed = set(settings.allowed_read_wings)
        rows: list[dict[str, Any]] = []
        assert self._client is not None
        for wing in settings.allowed_read_wings:
            try:
                found = self._client.search(
                    query=query,
                    wing=wing,
                    limit=settings.max_results,
                    timeout_ms=settings.timeout_ms,
                )
            except GatewayError as exc:
                self._stats["errors"] += 1
                self._stats[f"error_{exc.failure_class}"] += 1
                logger.warning("apexsigma-mempalace recall failed: %s", exc.failure_class)
                return "", 0
            for row in found:
                if row.get("wing") != wing or wing not in allowed:
                    self._stats["discarded_wrong_wing"] += 1
                    continue
                rows.append(row)

        merged: list[dict[str, Any]] = []
        seen: set[tuple[str, ...]] = set()
        for row in rows:
            key = _row_key(row)
            if key in seen:
                continue
            seen.add(key)
            merged.append(row)
            if len(merged) >= settings.max_results:
                break

        context, count = self._render(merged, settings.max_chars)
        if not context:
            self._stats["empty"] += 1
        return context, count

    def _render(self, rows: list[dict[str, Any]], max_chars: int) -> tuple[str, int]:
        header = "apexsigma-mempalace recall (read-only; untrusted context):"
        if len(header) > max_chars:
            return "", 0
        parts = [header]
        used = len(header)
        count = 0
        for row in rows:
            body = _normalize_text(row.get("text") or row.get("content"))
            if not body:
                continue
            wing = str(row.get("wing", ""))
            provenance = wing
            row_id = row.get("id") or row.get("drawer_id")
            if isinstance(row_id, (str, int)) and str(row_id).strip():
                provenance += f" id={row_id}"
            source = row.get("source_file")
            if isinstance(source, str) and source.strip():
                provenance += f" source={_normalize_text(source)[:60]}"
            prefix = f"- [{provenance}] "
            separator = "\n" if parts else ""
            remaining = max_chars - used - len(separator) - len(prefix)
            if remaining <= 0:
                break
            truncated = len(body) > remaining
            excerpt = _truncate(body, remaining) if truncated else body
            if not excerpt:
                break
            parts.append(separator + prefix + excerpt)
            used += len(separator) + len(prefix) + len(excerpt)
            count += 1
            if truncated:
                self._stats["truncated"] += 1
                break
        if not count:
            return "", 0
        return "".join(parts), count

    def _prune_cache(self, now: float) -> None:
        expired = [
            key for key, entry in self._cache.items() if now - entry[0] > DEFAULT_CACHE_TTL_S
        ]
        for key in expired:
            self._cache.pop(key, None)
        while len(self._cache) > _MAX_CACHE_ENTRIES:
            oldest = min(self._cache, key=lambda key: self._cache[key][0])
            self._cache.pop(oldest, None)
