# apexsigma-mempalace — Hermes memory provider (TN-MEMPALACE-800)

Standalone Hermes `MemoryProvider` plugin for `T-MEMPALACE-800`. The default
mode is read-only; it is not installed or activated by this change.

## What it does

- Calls MemPalace **only** through the configured `mcp_servers.<gateway_server>`
  MCP endpoint (default server name `apexsigma-gateway`), using the Gateway `serve`
  tool with `mempalace_search`.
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
- Read-only by default: `write_mode` defaults to `off`, `get_tool_schemas()` is empty, tool
  dispatch refuses, and `sync_turn` / `on_session_end` / `on_memory_write` /
  `on_pre_compress` / `queue_prefetch` do no work and make no Gateway calls.

## Approved-event write mode (TN-006)

`write_mode: approved_events` is an explicit, disabled-by-default path for
owner-approved events only. It accepts no raw turns, no lifecycle capture, no
diary writes and no `mempalace_checkpoint` (whose semantic duplicate check is
global and therefore not scope-safe). Each explicit event is written with
`mempalace_add_drawer`, whose deterministic wing/room/content id is scope-safe,
then read back under the configured own wing before a `stored` receipt is
reported. Empty/credential-like events and cross-scope ids are rejected. Receipts
and the bounded queue are process-memory only; timeout reconciliation uses
readback/retry and delete/supersede requires the prior event receipt in the same
process. Gateway permissions must separately allow the write/readback/delete
tools before activation; none of this is enabled by default.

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
        gateway_server: apexsigma-gateway  # optional MCP server entry name (letters/digits/_/-)
        prefetch:
          max_results: 3
          max_chars: 1500
          timeout_ms: 2000
        allowed_models: []           # optional restriction; never grants a route
```

The Gateway URL and `Authorization` header come from the selected
`mcp_servers.<gateway_server>` entry (default `apexsigma-gateway`) after Hermes
`${VAR}` expansion; credentials are never in plugin settings, logs or output.
`gateway_server` must be a non-empty plain identifier (letters, digits, `_`, `-`);
anything else fails closed with a settings error.

## Tests

```bash
python3 -m unittest discover -s hermes_plugin/apexsigma-mempalace/tests -v
# From the repo root with the installed Hermes Python, not a source-tree override:
for mode in in_process host; do
  env -i PATH="$PATH" TMPDIR="$TMPDIR" "$(command -v python3)" -B hermes_plugin/tests/route_smoke.py "$mode" || exit 1
done
```

The unit suite uses a scripted fake transport. The smoke test loads the real
Hermes plugin manager with a disposable home and a loopback fixture Gateway.
Neither test calls an inference service or the production Gateway. It needs the installed Hermes `agent.memory_provider` module on
`PYTHONPATH` (the test bootstrap falls back to `HERMES_AGENT_DIR` or
`~/.hermes/hermes-agent`).

Coverage: success, Gateway/MCP error, malformed envelope, 401/403, timeout,
wrong-wing discard, scope validation, context budget, cache isolation, fail-open,
config loading, the AT-07 no-write proof, G2 route allow/deny policy, configurable
`gateway_server`, and TN-006 approved-event receipts,
scope-safe duplicate control, retry/timeout reconciliation and bounded queue.

## Known gaps / risks

- The MCP Streamable-HTTP handshake is covered by fake-transport tests. A live
  dry-run through the configured `tyr` Gateway completed without error and
  returned no rows; full AT-02 evidence with a populated approved wing is still
  required.
- `on_turn_start` supplies a model, not an inference destination. `prefetch` returns
  empty text so Hermes cannot persist or replay private excerpts on a fallback.
  It holds a bounded scrubbed query and an exact content fingerprint in memory.
- `llm_request` checks **each attempt before lookup or cache access**. Only direct
  `openai` (`https://api.openai.com/v1`), `anthropic` (`https://api.anthropic.com`
  or its `/v1` root), and the owner-approved Anthropic subscription SDK route
  (OD-08: provider `claude-subscription-directsdk-experimental`, base URL
  `process://claude-subscription-directsdk-experimental`, `claude` models) qualify.
  No other aliases, proxies, custom endpoints or Codex routes. Model patterns only
  narrow access. Missing metadata or unavailable middleware means no automatic recall.
- Pilot scope: primary text turns only. A session, turn, model or last-user-text
  mismatch skips injection, including unsupported message shapes and tool follow-ups.
  The middleware edits a copy, not history. Its bounded worker can time out without
  blocking inference indefinitely; native prefetch status cannot announce a late hit.
- Trusted boundary: Hermes supplies resolved route metadata and rebuilds each attempt.
  Verify the deployed transport and any later middleware before activation. This is
  not a network firewall and does not remove text already present in history.
- Caller identity / wing isolation is enforced by the Gateway (OD-03); this
  provider's `profile` label is not an authorization boundary.
- Cache is process-memory only (TTL 300s, per session/profile), so it disappears
  on restart; no cross-session dependence.
