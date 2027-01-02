"""Read-only Hermes memory provider for MemPalace via the ApexSigma Gateway."""

from __future__ import annotations

import hashlib
import json
import logging
import re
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
    PROVIDER_ID,
    Settings,
    SettingsError,
    model_allowed,
    parse_settings,
)

logger = logging.getLogger("apexsigma_mempalace")

_MAX_CACHE_ENTRIES = 64
_MAX_QUERY_CHARS = 250
WRITE_MODE_APPROVED_EVENTS = "approved_events"
WRITE_ROOM = "approved-events"
_MAX_EVENT_ID_CHARS = 128
_MAX_SOURCE_CHARS = 120
_READBACK_LIMIT = 3
_SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{16,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{12,}={0,2}"),
    re.compile(r"(?i)\b(?:password|passwd|api[_-]?key|access[_-]?token)\s*[:=]\s*\S+"),
)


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
        self._write_lock = threading.RLock()
        self._write_pending: dict[str, dict[str, Any]] = {}
        self._write_receipts: dict[str, dict[str, Any]] = {}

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
        """No recursive mirroring."""
        return None

    # -- Explicit approved-event persistence --------------------------------
    #
    # Only an explicit approved-event call reaches this path; lifecycle hooks
    # never enqueue. Writes use Hub add_drawer (deterministic wing/room/content
    # id, scope-safe) rather than checkpoint (global unscoped dedup).

    def submit_approved_events(self, events: list[dict[str, Any]]) -> dict[str, Any]:
        """Enqueue explicit approved events, process them, and return per-item receipts."""
        if not isinstance(events, list):
            return {
                "added": [],
                "duplicates": [],
                "errors": [{"status": "failed", "error": "events must be a list"}],
                "pending": [],
            }
        with self._write_lock:
            if not self._resolve():
                self._stats["write_rejected"] += 1
                return {
                    "added": [],
                    "duplicates": [],
                    "errors": [{"status": "failed", "error": "provider unavailable"}],
                    "pending": [],
                }
            for index, event in enumerate(events):
                self._enqueue_locked(event, index)
            return self._process_pending_locked()

    def enqueue_approved_event(self, event: dict[str, Any]) -> dict[str, Any]:
        """Queue one approved event without sending it yet (bounded backpressure)."""
        with self._write_lock:
            if not self._resolve():
                return {"status": "failed", "error": "provider unavailable"}
            return self._enqueue_locked(event, 0)

    def process_pending_writes(self) -> dict[str, Any]:
        """Send queued events and reconcile any unknown/timeout attempts."""
        with self._write_lock:
            if not self._resolve():
                return self._write_receipt_view()
            return self._process_pending_locked()

    def reconcile_writes(self) -> dict[str, Any]:
        return self.process_pending_writes()

    def write_receipt(self) -> dict[str, Any]:
        with self._write_lock:
            return self._write_receipt_view()

    def pending_writes(self) -> list[dict[str, Any]]:
        with self._write_lock:
            seen: set[str] = set()
            out: list[dict[str, Any]] = []
            for event_id in self._write_pending:
                seen.add(event_id)
                receipt = self._write_receipts.get(event_id) or {
                    "event_id": event_id,
                    "status": "pending",
                }
                out.append(self._public_receipt(receipt))
            for event_id, receipt in self._write_receipts.items():
                if receipt.get("status") == "pending" and event_id not in seen:
                    out.append(self._public_receipt(receipt))
            return out

    def delete_approved_event(self, event_id: str) -> dict[str, Any]:
        """Delete one previously stored event, refusing cross-scope records."""
        with self._write_lock:
            error = self._write_ready_error()
            if error:
                return {"deleted": [], "errors": [{"event_id": event_id, **error}]}
            settings = self._settings
            assert settings is not None and self._client is not None
            receipt = self._write_receipts.get(event_id)
            drawer_id = receipt.get("drawer_id") if receipt else None
            if not receipt or not drawer_id:
                return {
                    "deleted": [],
                    "errors": [
                        {"event_id": event_id, "status": "failed", "error": "event_unknown"}
                    ],
                }
            try:
                current = self._client.get_drawer(
                    drawer_id=drawer_id, timeout_ms=settings.timeout_ms
                )
            except GatewayError as exc:
                self._stats["write_errors"] += 1
                if exc.failure_class == "timeout":
                    self._set_pending(
                        event_id, "delete_readback_timeout_unknown", drawer_id=drawer_id
                    )
                return {
                    "deleted": [],
                    "errors": [
                        {
                            "event_id": event_id,
                            "status": "pending" if exc.failure_class == "timeout" else "failed",
                            "error": f"delete_readback_{exc.failure_class}",
                        }
                    ],
                }
            if current.get("error"):
                return {
                    "deleted": [],
                    "errors": [
                        {"event_id": event_id, "status": "failed", "error": "event_not_found"}
                    ],
                }
            if current.get("wing") != settings.wing:
                return {
                    "deleted": [],
                    "errors": [
                        {
                            "event_id": event_id,
                            "status": "failed",
                            "error": "cross_scope_delete_refused",
                        }
                    ],
                }
            try:
                result = self._client.delete_drawer(
                    drawer_id=drawer_id, timeout_ms=settings.timeout_ms
                )
            except GatewayError as exc:
                self._stats["write_errors"] += 1
                if exc.failure_class == "timeout":
                    self._set_pending(event_id, "delete_timeout_unknown", drawer_id=drawer_id)
                return {
                    "deleted": [],
                    "errors": [
                        {
                            "event_id": event_id,
                            "status": "pending" if exc.failure_class == "timeout" else "failed",
                            "error": f"delete_{exc.failure_class}",
                        }
                    ],
                }
            if not result.get("success"):
                return {
                    "deleted": [],
                    "errors": [
                        {"event_id": event_id, "status": "failed", "error": "hub_refused_delete"}
                    ],
                }
            receipt["status"] = "deleted"
            self._stats["write_deleted"] += 1
            return {
                "deleted": [{"event_id": event_id, "drawer_id": drawer_id, "status": "deleted"}],
                "errors": [],
            }

    def get_tool_schemas(self) -> list[dict[str, Any]]:
        """No automatic tool schemas are exposed in any mode."""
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

    # -- Approved-event write internals --------------------------------------

    def _write_ready_error(self) -> Optional[dict[str, str]]:
        settings = self._settings
        if settings is None or self._client is None:
            return {"status": "failed", "error": "provider unavailable"}
        if settings.write_mode != WRITE_MODE_APPROVED_EVENTS:
            self._stats["write_rejected"] += 1
            return {"status": "failed", "error": "write_mode_off"}
        if not settings.wing or settings.wing == "hermes-memory-shared":
            return {"status": "failed", "error": "write_scope_invalid"}
        return None

    @staticmethod
    def _valid_event_id(value: Any) -> bool:
        return (
            isinstance(value, str)
            and 0 < len(value) <= _MAX_EVENT_ID_CHARS
            and value == value.strip()
            and not any(ch.isspace() or ord(ch) < 32 for ch in value)
        )

    def _validate_event(self, event: Any, settings: Settings):
        if not isinstance(event, dict):
            return None, "event must be an object"
        event_id = event.get("event_id")
        if not self._valid_event_id(event_id):
            return None, "event_id must be a stable non-empty token"
        content = event.get("content")
        if not isinstance(content, str) or not content.strip():
            return None, "content must be a non-empty string"
        source = event.get("source")
        if not isinstance(source, str) or not source.strip():
            return None, "source must be a non-empty string"
        source = _normalize_text(source)
        if len(source) > _MAX_SOURCE_CHARS:
            return None, "source is too long"
        if any(pattern.search(content) or pattern.search(source) for pattern in _SECRET_PATTERNS):
            return None, "content rejected: credential-like value"
        wing = event.get("wing")
        if wing is not None and wing != settings.wing:
            return None, "event wing is outside configured write scope"
        supersedes = event.get("supersedes")
        corrects = event.get("corrects")
        if supersedes and corrects and supersedes != corrects:
            return None, "conflicting supersedes/corrects"
        supersedes = supersedes or corrects
        if supersedes is not None:
            if not self._valid_event_id(supersedes) or supersedes == event_id:
                return None, "invalid supersedes event_id"
        return (
            {
                "event_id": event_id,
                "content": content,
                "source": source,
                "supersedes": supersedes,
            },
            "",
        )

    @staticmethod
    def _provenance(event: dict[str, Any]) -> str:
        return f"{event['source']} event={event['event_id']}"

    @staticmethod
    def _public_receipt(receipt: dict[str, Any]) -> dict[str, Any]:
        fields = ("event_id", "status", "drawer_id", "reason", "error", "reconciled", "retried")
        return {key: receipt[key] for key in fields if receipt.get(key) not in (None, "")}

    def _record_error_locked(
        self, event_id: Any, error: str, *, index: int = 0, suffix: str = "error"
    ) -> dict[str, Any]:
        key = event_id if isinstance(event_id, str) and event_id else f"invalid-{index}"
        receipt = {
            "event_id": key,
            "status": "failed",
            "error": error,
        }
        self._write_receipts[f"{key}#{suffix}"] = receipt
        self._stats["write_errors"] += 1
        return self._public_receipt(receipt)

    def _enqueue_locked(self, event: Any, index: int = 0) -> dict[str, Any]:
        error = self._write_ready_error()
        raw_id = event.get("event_id") if isinstance(event, dict) else None
        if error:
            return self._record_error_locked(raw_id, error["error"], index=index, suffix="rejected")
        settings = self._settings
        assert settings is not None
        normalized, validation_error = self._validate_event(event, settings)
        if validation_error:
            return self._record_error_locked(
                raw_id, validation_error, index=index, suffix="invalid"
            )
        event_id = normalized["event_id"]
        content_hash = hashlib.sha256(normalized["content"].encode()).hexdigest()[:16]
        existing = self._write_receipts.get(event_id)
        if existing and existing.get("content_hash") and existing["content_hash"] != content_hash:
            return self._record_error_locked(
                event_id, "event_id_content_conflict", index=index, suffix="conflict"
            )
        if existing and existing.get("status") in ("stored", "duplicate"):
            self._stats["write_duplicates"] += 1
            public = {
                **self._public_receipt(existing),
                "status": "duplicate",
                "reason": "event_id_already_stored",
            }
            self._write_receipts[f"{event_id}#duplicate"] = {
                **existing,
                **public,
            }
            return public
        if event_id in self._write_pending:
            self._stats["write_duplicates"] += 1
            return self._public_receipt(
                self._write_receipts.get(event_id)
                or {"event_id": event_id, "status": "pending", "reason": "already_queued"}
            )
        if len(self._write_pending) >= settings.write_queue_max:
            self._stats["write_queue_full"] += 1
            receipt = {
                "event_id": event_id,
                "status": "pending",
                "reason": "queue_full",
                "error": "queue_full",
                "content_hash": content_hash,
            }
            self._write_receipts[event_id] = receipt
            return self._public_receipt(receipt)
        self._write_pending[event_id] = {
            "event": normalized,
            "attempted": False,
            "drawer_id": None,
        }
        self._write_receipts[event_id] = {
            "event_id": event_id,
            "status": "pending",
            "reason": "queued",
            "content_hash": content_hash,
        }
        self._stats["write_submitted"] += 1
        return self._public_receipt(self._write_receipts[event_id])

    def _set_receipt(self, event_id: str, status: str, **fields: Any) -> None:
        receipt = self._write_receipts.setdefault(event_id, {"event_id": event_id})
        receipt["status"] = status
        for key in ("reason", "error", "reconciled", "retried"):
            receipt.pop(key, None)
        if status == "failed":
            receipt.pop("drawer_id", None)
        for key, value in fields.items():
            if value not in (None, ""):
                receipt[key] = value

    def _set_pending(self, event_id: str, reason: str, **fields: Any) -> None:
        receipt = self._write_receipts.setdefault(event_id, {"event_id": event_id})
        receipt["status"] = "pending"
        receipt["reason"] = reason
        receipt.pop("error", None)
        for key, value in fields.items():
            if value not in (None, ""):
                receipt[key] = value
        self._stats["write_pending"] += 1

    def _write_receipt_view(self) -> dict[str, Any]:
        view: dict[str, Any] = {
            "added": [],
            "duplicates": [],
            "errors": [],
            "pending": [],
        }
        for receipt in self._write_receipts.values():
            status = receipt.get("status")
            bucket = {
                "stored": "added",
                "duplicate": "duplicates",
                "failed": "errors",
                "pending": "pending",
            }.get(status)
            if bucket:
                view[bucket].append(self._public_receipt(receipt))
        return view

    def _process_pending_locked(self) -> dict[str, Any]:
        if self._write_ready_error():
            return self._write_receipt_view()
        settings = self._settings
        assert settings is not None and self._client is not None
        for event_id in list(self._write_pending):
            entry = self._write_pending.get(event_id)
            if entry is not None and not self._process_entry(settings, entry):
                self._write_pending.pop(event_id, None)
        return self._write_receipt_view()

    def _verify_drawer(
        self, settings: Settings, drawer_id: str, event: dict[str, Any], provenance: str
    ):
        assert self._client is not None
        try:
            payload = self._client.get_drawer(drawer_id=drawer_id, timeout_ms=settings.timeout_ms)
        except GatewayError as exc:
            if exc.failure_class == "timeout":
                return "pending", "timeout"
            return "pending", exc.failure_class
        if payload.get("error"):
            return "not_found", "not_found"
        if payload.get("wing") != settings.wing or payload.get("content") != event["content"]:
            return "mismatch", "scope_or_content"
        return "stored", ""

    def _search_readback(
        self, settings: Settings, event: dict[str, Any], provenance: str
    ) -> tuple[Optional[dict[str, Any]], str]:
        assert self._client is not None
        try:
            rows = self._client.search(
                query=event["content"][:_MAX_QUERY_CHARS],
                wing=settings.wing,
                limit=_READBACK_LIMIT,
                timeout_ms=settings.timeout_ms,
                source_file=provenance,
            )
        except GatewayError as exc:
            self._stats[f"write_error_{exc.failure_class}"] += 1
            return None, exc.failure_class
        for row in rows:
            if row.get("wing") != settings.wing or row.get("source_file") != provenance:
                continue
            body = _normalize_text(row.get("text") or row.get("content"))
            if body != _normalize_text(event["content"]):
                continue
            return row, ""
        return None, ""

    def _resolve_prior(self, settings: Settings, event: dict[str, Any]):
        prior_event = event.get("supersedes")
        prior_receipt = self._write_receipts.get(prior_event) if prior_event else None
        prior_drawer = prior_receipt.get("drawer_id") if prior_receipt else None
        if (
            not prior_receipt
            or not prior_drawer
            or prior_receipt.get("status") not in ("stored", "duplicate")
        ):
            return None, "supersedes_unknown_event"
        assert self._client is not None
        try:
            current = self._client.get_drawer(
                drawer_id=prior_drawer, timeout_ms=settings.timeout_ms
            )
        except GatewayError as exc:
            if exc.failure_class == "timeout":
                return None, "__pending__"
            return None, f"supersedes_check_{exc.failure_class}"
        if current.get("error"):
            return None, "supersedes_unknown_event"
        if current.get("wing") != settings.wing:
            return None, "cross_scope_supersede_refused"
        return prior_drawer, ""

    def _delete_prior(self, settings: Settings, prior_event: str, prior_drawer: str) -> bool:
        assert self._client is not None
        try:
            current = self._client.get_drawer(
                drawer_id=prior_drawer, timeout_ms=settings.timeout_ms
            )
            if current.get("error") or current.get("wing") != settings.wing:
                return False
            result = self._client.delete_drawer(
                drawer_id=prior_drawer, timeout_ms=settings.timeout_ms
            )
        except GatewayError:
            self._stats["write_errors"] += 1
            return False
        if not result.get("success"):
            return False
        receipt = self._write_receipts.get(prior_event)
        if receipt:
            receipt["status"] = "superseded"
        self._stats["write_deleted"] += 1
        return True

    def _process_entry(self, settings: Settings, entry: dict[str, Any]) -> bool:
        assert self._client is not None
        event = entry["event"]
        event_id = event["event_id"]
        provenance = self._provenance(event)
        if entry.get("attempted"):
            if entry.get("drawer_id"):
                verdict, detail = self._verify_drawer(
                    settings, entry["drawer_id"], event, provenance
                )
                if verdict == "stored":
                    if event.get("supersedes") and not entry.get("superseded_done"):
                        prior_event = event["supersedes"]
                        prior_receipt = self._write_receipts.get(prior_event) or {}
                        prior_drawer = entry.get("supersedes_drawer_id") or prior_receipt.get(
                            "drawer_id"
                        )
                        if not prior_drawer or not self._delete_prior(
                            settings, prior_event, prior_drawer
                        ):
                            self._set_pending(
                                event_id, "supersede_delete_failed", drawer_id=entry["drawer_id"]
                            )
                            return True
                    self._stats["write_reconciled"] += 1
                    self._set_receipt(
                        event_id,
                        "stored",
                        drawer_id=entry["drawer_id"],
                        reconciled="readback_after_timeout",
                    )
                    return False
                if verdict == "pending":
                    self._set_pending(event_id, f"readback_{detail}", drawer_id=entry["drawer_id"])
                    return True
                if verdict == "mismatch":
                    self._stats["write_errors"] += 1
                    self._set_receipt(
                        event_id, "failed", error="readback_mismatch", drawer_id=entry["drawer_id"]
                    )
                    return False
            else:
                row, search_error = self._search_readback(settings, event, provenance)
                if search_error:
                    self._set_pending(event_id, f"reconcile_{search_error}")
                    return True
                if row:
                    drawer_id = row.get("id") or row.get("drawer_id")
                    self._stats["write_reconciled"] += 1
                    self._set_receipt(
                        event_id,
                        "stored",
                        drawer_id=str(drawer_id) if drawer_id else None,
                        reconciled="readback_after_timeout",
                    )
                    return False
            entry["retried"] = True
        prior_id = None
        if event.get("supersedes"):
            prior_id, prior_error = self._resolve_prior(settings, event)
            if prior_error == "__pending__":
                self._set_pending(event_id, "supersede_check_timeout")
                return True
            if prior_error:
                self._stats["write_errors"] += 1
                self._set_receipt(event_id, "failed", error=prior_error)
                return False
        try:
            payload = self._client.add_drawer(
                wing=settings.wing,
                room=WRITE_ROOM,
                content=event["content"],
                source_file=provenance,
                timeout_ms=settings.timeout_ms,
            )
        except GatewayError as exc:
            if exc.failure_class == "timeout":
                entry["attempted"] = True
                self._stats["write_timeout"] += 1
                self._set_pending(event_id, "timeout_unknown")
                return True
            self._stats["write_errors"] += 1
            self._set_receipt(event_id, "failed", error=exc.failure_class)
            return False
        if not isinstance(payload, dict):
            self._stats["write_errors"] += 1
            self._set_receipt(event_id, "failed", error="malformed_hub_result")
            return False
        if not payload.get("success"):
            self._stats["write_errors"] += 1
            raw_error = str(payload.get("error") or "hub_refused")
            self._set_receipt(event_id, "failed", error=raw_error[:120])
            return False
        drawer_id = payload.get("drawer_id")
        if not isinstance(drawer_id, str) or not drawer_id:
            entry["attempted"] = True
            self._set_pending(event_id, "missing_drawer_id")
            return True
        entry["drawer_id"] = drawer_id
        entry["attempted"] = True
        verdict, detail = self._verify_drawer(settings, drawer_id, event, provenance)
        if verdict == "pending":
            self._set_pending(event_id, f"readback_{detail}", drawer_id=drawer_id)
            return True
        if verdict == "not_found":
            self._set_pending(event_id, "readback_not_found", drawer_id=drawer_id)
            return True
        if verdict == "mismatch":
            self._stats["write_errors"] += 1
            self._set_receipt(event_id, "failed", error="readback_mismatch", drawer_id=drawer_id)
            return False
        if prior_id:
            if not self._delete_prior(settings, event["supersedes"], prior_id):
                entry["supersedes_drawer_id"] = prior_id
                self._set_pending(event_id, "supersede_delete_failed", drawer_id=drawer_id)
                return True
            entry["superseded_done"] = True
        if payload.get("reason") == "already_exists":
            self._stats["write_duplicates"] += 1
            self._set_receipt(event_id, "duplicate", drawer_id=drawer_id, reason="already_exists")
        else:
            self._stats["write_added"] += 1
            self._set_receipt(
                event_id,
                "stored",
                drawer_id=drawer_id,
                reconciled="retried_after_timeout" if entry.get("retried") else None,
            )
        return False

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
                gateway_server = settings.gateway_server
                raw_server = _nested(config, ("mcp_servers", gateway_server))
                if (
                    not isinstance(raw_server, dict)
                    or not isinstance(raw_server.get("url"), str)
                    or not raw_server["url"]
                ):
                    raise SettingsError(f"mcp_servers.{gateway_server}.url is not configured")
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
                        gateway_server, _interpolate_env_vars(raw_server)
                    )
                finally:
                    if scope_token is not None:
                        reset_secret_scope(scope_token)
                if (
                    not isinstance(server, dict)
                    or not isinstance(server.get("url"), str)
                    or not server["url"]
                ):
                    raise SettingsError(f"mcp_servers.{gateway_server}.url is not configured")
                url = server["url"]
                if not url.startswith(("http://", "https://")):
                    raise SettingsError(f"mcp_servers.{gateway_server}.url must be http(s)")
                headers = server.get("headers") or {}
                if not isinstance(headers, dict):
                    raise SettingsError(f"mcp_servers.{gateway_server}.headers must be a mapping")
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
            raw = row.get("text") or row.get("content")
            body = raw if isinstance(raw, str) else ""
            if not body.strip():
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
