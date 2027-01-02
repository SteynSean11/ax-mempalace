"""Configuration schema and scope policy for the apexsigma-mempalace provider."""

from __future__ import annotations

import re
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import Any

PROVIDER_ID = "apexsigma-mempalace"
GATEWAY_SERVER_ID = "apexsigma-gateway"
CANONICAL_HUB_SERVER_ID = "apexsigma_mempalace_hub"

# Owner-approved (OD-02) dedicated wings. Anything else is default-deny.
APPROVED_WINGS = (
    "hermes-memory-default",
    "hermes-memory-tyr",
    "hermes-memory-erotes-wolf",
    "hermes-memory-shared",
)

# Owner-approved inference destinations (OD-08). A model outside this list gets no recall.
DIRECT_ROUTES = {
    "anthropic": (("https://api.anthropic.com", "https://api.anthropic.com/v1"), ("claude",)),
    "openai": (("https://api.openai.com/v1",), ("gpt", "o1", "o3", "o4", "chatgpt")),
    # Owner-approved Anthropic subscription SDK route (OD-08).
    "claude-subscription-directsdk-experimental": (
        ("process://claude-subscription-directsdk-experimental",),
        ("claude",),
    ),
}

MAX_RESULTS_CAP = 3
MAX_CHARS_CAP = 1500
MAX_TIMEOUT_MS = 8000
DEFAULT_TIMEOUT_MS = 2000
DEFAULT_CACHE_TTL_S = 300.0
WRITE_MODES = ("off", "approved_events")
DEFAULT_WRITE_QUEUE_MAX = 32
MAX_WRITE_QUEUE = 1024


class SettingsError(ValueError):
    """Invalid or missing provider settings. Fail closed."""


@dataclass(frozen=True)
class Settings:
    profile: str
    wing: str
    allowed_read_wings: tuple[str, ...]
    write_mode: str
    max_results: int
    max_chars: int
    timeout_ms: int
    allowed_models: tuple[str, ...]
    write_queue_max: int = DEFAULT_WRITE_QUEUE_MAX
    gateway_server: str = GATEWAY_SERVER_ID


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _bounded_int(value: Any, name: str, minimum: int, maximum: int, default: int) -> int:
    if value is None:
        return default
    if not _is_int(value) or not minimum <= value <= maximum:
        raise SettingsError(f"{name} must be an integer between {minimum} and {maximum}")
    return value


def _wing_name(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise SettingsError(f"{field} must be a string")
    if not value or value != value.strip() or len(value) > 64 or any(ch.isspace() for ch in value):
        raise SettingsError(f"{field} is not a valid wing name")
    if value not in APPROVED_WINGS:
        raise SettingsError(f"{field} is not an owner-approved wing")
    return value


def parse_settings(raw: Any) -> Settings:
    """Validate settings strictly; every scope failure raises SettingsError (fail closed)."""
    if not isinstance(raw, dict):
        raise SettingsError(
            "settings must be a mapping under plugins.entries.apexsigma-mempalace.settings"
        )

    profile = raw.get("profile", "")
    if not isinstance(profile, str) or any(ch.isspace() for ch in profile.strip()):
        raise SettingsError("profile must be a plain label string")

    wing = raw.get("wing", "")
    if wing not in ("", None):
        wing = _wing_name(wing, "wing")
    else:
        wing = ""

    write_mode = raw.get("write_mode", "off")
    if write_mode is False:  # bare YAML `off` parses as boolean False
        write_mode = "off"
    if write_mode not in WRITE_MODES:
        raise SettingsError("write_mode must be 'off' or 'approved_events'")
    if write_mode == "approved_events":
        if not wing:
            raise SettingsError("wing must be configured when write_mode is approved_events")
        if wing == "hermes-memory-shared":
            raise SettingsError("hermes-memory-shared is read-only; choose the profile's own wing")
    allowed = raw.get("allowed_read_wings")
    if not isinstance(allowed, list) or not allowed:
        raise SettingsError("allowed_read_wings must be a non-empty list of approved wings")
    wings: list[str] = []
    for item in allowed:
        checked = _wing_name(item, "allowed_read_wings")
        if checked in wings:
            raise SettingsError("allowed_read_wings must not contain duplicates")
        wings.append(checked)
    if write_mode == "approved_events" and wing not in wings:
        raise SettingsError("wing must be included in allowed_read_wings")

    prefetch = raw.get("prefetch", {})
    if prefetch is None:
        prefetch = {}
    if not isinstance(prefetch, dict):
        raise SettingsError("prefetch must be a mapping")
    max_results = _bounded_int(
        prefetch.get("max_results"), "prefetch.max_results", 1, MAX_RESULTS_CAP, MAX_RESULTS_CAP
    )
    max_chars = _bounded_int(
        prefetch.get("max_chars"), "prefetch.max_chars", 1, MAX_CHARS_CAP, MAX_CHARS_CAP
    )
    timeout_ms = _bounded_int(
        prefetch.get("timeout_ms"), "prefetch.timeout_ms", 1, MAX_TIMEOUT_MS, DEFAULT_TIMEOUT_MS
    )

    models_raw = raw.get("allowed_models", [])
    if models_raw is None:
        models_raw = []
    if not isinstance(models_raw, list) or any(
        not isinstance(m, str) or not m.strip() for m in models_raw
    ):
        raise SettingsError("allowed_models must be a list of non-empty model patterns")
    allowed_models = tuple(m.strip() for m in models_raw)

    gateway_server = raw.get("gateway_server", GATEWAY_SERVER_ID)
    if not isinstance(gateway_server, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", gateway_server):
        raise SettingsError("gateway_server must be a plain identifier (letters, digits, _ or -)")

    write_queue = raw.get("write_queue", {})
    if write_queue is None:
        write_queue = {}
    if not isinstance(write_queue, dict):
        raise SettingsError("write_queue must be a mapping")
    write_queue_max = _bounded_int(
        write_queue.get("max_pending"),
        "write_queue.max_pending",
        1,
        MAX_WRITE_QUEUE,
        DEFAULT_WRITE_QUEUE_MAX,
    )

    return Settings(
        profile=profile.strip(),
        wing=wing,
        allowed_read_wings=tuple(wings),
        write_mode=write_mode,
        max_results=max_results,
        max_chars=max_chars,
        timeout_ms=timeout_ms,
        allowed_models=allowed_models,
        write_queue_max=write_queue_max,
        gateway_server=gateway_server,
    )


def model_allowed(
    model: str, allowed_models: tuple[str, ...], *, provider: str = "", base_url: str = ""
) -> bool:
    """Only Hermes' resolved request route can grant recall; patterns can only narrow it."""
    if not all(
        isinstance(s, str) and s and not any(c.isspace() for c in s)
        for s in (model, provider, base_url)
    ):
        return False
    route = DIRECT_ROUTES.get(provider)
    if not route or base_url.removesuffix("/") not in route[0]:
        return False
    bare = model.removeprefix(provider + "/")
    family = bare.partition("-")[0]
    if (
        "/" in bare
        or family not in route[1]
        or (bare == family and family not in ("o1", "o3", "o4"))
        or bare.endswith("-")
    ):
        return False
    return not allowed_models or any(
        name == pattern or (("*" in pattern or "?" in pattern) and fnmatchcase(name, pattern))
        for name in (model, bare)
        for pattern in allowed_models
    )
