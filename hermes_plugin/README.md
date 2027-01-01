# apexsigma-mempalace — read-only Hermes memory provider (TN-MEMPALACE-800-003)

Standalone Hermes `MemoryProvider` plugin implementing the read-only pilot for
`T-MEMPALACE-800`. It is not installed or activated by this change.

## What it does

- Calls MemPalace **only** through the configured `mcp_servers.apexsigma-gateway`
  MCP endpoint, using the Gateway `serve` tool with `mempalace_search`.
- Validates the Gateway envelope (`success`, `server == apexsigma_mempalace_hub`,
  `result.is_error`, `result.content[0].text` JSON with a `results` list).
- Default-deny scope: every request carries an explicit wing from
  `allowed_read_wings`, restricted to the four owner-approved wings
  (`hermes-memory-default`, `hermes-memory-tyr`, `hermes-memory-erotes-wolf`,
  `hermes-memory-shared`). Historical `wing_hermes-*`, Mercator/vida and malformed
  wing names cannot be configured or returned.
- Re-checks every returned row against the requested wing and discards mismatches.
- Returns at most 3 excerpts and at most 1500 characters per turn (whole rendered
  block, including the minimal wrapper/provenance).
- Session- and profile-scoped in-memory cache; no class/module-level state.
- Fail-open for Hermes: auth failure, timeout, MCP error, malformed envelope or
  server mismatch returns empty context and records a failure class/counter.
- Read-only: `write_mode` must be `off`; `get_tool_schemas()` is empty, tool
  dispatch refuses, and `sync_turn` / `on_session_end` / `on_memory_write` /
  `on_pre_compress` / `queue_prefetch` do no work and make no Gateway calls.

## Layout

```text
hermes_plugin/
└── apexsigma-mempalace/          # directory name is the provider id for discovery
    ├── plugin.yaml
    ├── __init__.py               # register(ctx) -> Provider()
    ├── provider.py               # MemoryProvider lifecycle, scope, budget, cache
    ├── gateway.py                # Gateway serve transport + envelope classification
    ├── schemas.py                # settings validation, wing/model policy
    └── tests/                    # stdlib unittest suite, fake transport only
```

## Configuration (owner applies later; not done here)

Copy `hermes_plugin/apexsigma-mempalace/` into the approved profile's
`$HERMES_HOME/plugins/` and select the provider through supported Hermes commands.
Example settings:

```yaml
memory:
  provider: apexsigma-mempalace
plugins:
  entries:
    apexsigma-mempalace:
      settings:
        profile: tyr                 # audit label only; not a security boundary
        wing: hermes-memory-tyr      # future write wing; unused while off
        allowed_read_wings:
          - hermes-memory-tyr
          - hermes-memory-shared
        write_mode: off
        prefetch:
          max_results: 3
          max_chars: 1500
          timeout_ms: 2000
        allowed_models: []           # empty => owner-approved OpenAI/Anthropic prefixes
```

The Gateway URL and `Authorization` header come from the profile's existing
`mcp_servers.apexsigma-gateway` entry after Hermes `${VAR}` expansion; credentials
are never in plugin settings, logs or output.

## Tests

```bash
python3 -m unittest discover -s hermes_plugin/apexsigma-mempalace/tests -v
```

The suite uses a scripted fake Gateway transport and never contacts a live
service. It needs the installed Hermes `agent.memory_provider` module on
`PYTHONPATH` (the test bootstrap falls back to `HERMES_AGENT_DIR` or
`~/.hermes/hermes-agent`).

Coverage: success, Gateway/MCP error, malformed envelope, 401/403, timeout,
wrong-wing discard, scope validation, context budget, cache isolation, fail-open,
config loading and the AT-07 no-write proof.

## Known gaps / risks

- The MCP Streamable-HTTP handshake is covered by fake-transport tests. A live
  dry-run through the configured `tyr` Gateway completed without error and
  returned no rows; full AT-02 evidence with a populated approved wing is still
  required.
- `queue_prefetch` is a deliberate no-op; `prefetch` performs one bounded,
  synchronous recall (Hermes already bounds it on a background thread).
- Model gate relies on the `model` passed to `on_turn_start`; if no model has been
  observed, recall is disabled (MP-RECALL-007 fail-closed). Only approved models
  (OpenAI/Anthropic prefixes or configured `allowed_models`) get recall.
- Caller identity / wing isolation is enforced by the Gateway (OD-03); this
  provider's `profile` label is not an authorization boundary.
- Cache is process-memory only (TTL 300s, per session/profile), so it disappears
  on restart; no cross-session dependence.
