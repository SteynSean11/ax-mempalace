# TEK-MEMPALACE-800 — MemPalace Provider Technical Design

**Track:** `T-MEMPALACE-800` (owner-ratified 2027-01-02)
**Status:** Approved — owner-ratified 2027-01-02
**Date:** 2027-01-01  
**Author:** Týr  
**Companion documents:** `PRD-MEMPALACE-800.md`, `SPEC-MEMPALACE-800.md`

## 1. Purpose and constraints

This track is adjacent to `T-MEMPALACE-700` (persistent backend and hook transport). It consumes the existing Hub and Gateway and does not own backend deployment or storage migration.

`T-MEM-800` in `ax-trax` is a separate central-memory Gateway/Omega contract. This design is MemPalace-provider-side and must be reconciled with that contract before implementation; do not assume this route replaces it.

This design describes a Hermes memory-provider plugin that gives approved profiles scoped automatic recall and, later, verified selective persistence through the existing MemPalace Hub. It does not change the Hub, storage backend or Hermes core. The sole Gateway exception is the isolated TN-004 access-policy candidate in AD-05; the owner ratified implementation on 2027-01-02, and live G2 scope remains read-only.

Fixed constraints:

- One writer topology: Hermes -> ApexSigma Gateway -> MemPalace Hub. No direct database, local palace, separate Hub or independent ingestion daemon.
- Hermes native `MEMORY.md`, `USER.md`, `state.db`, session history and `SOUL.md` remain intact.
- Only one external memory provider can be active per Hermes profile; built-in memory remains alongside it.
- Read-only pilot comes before any automatic persistence.
- Memory access is default-deny and scope-limited; Mercator/vida are excluded.
- No assumption that the current storage remains Chroma forever. The provider talks MCP, not Chroma or PostgreSQL.

## 2. Current topology observed on hub01

```text
default ── (no MCP route) ──┐
                             │
tyr ─── apexsigma-gateway ───┼── MemPalace Hub ── Chroma
erotes-wolf ─ apexsigma-gateway ┘
                             │
                    future storage:
                    PostgreSQL 18 / pgvector / AGE?
```

Current facts relevant to the design:

- `apexsigma-mempalace-hub.service` is active and serves MemPalace over HTTP at `127.0.0.1:8771/mcp`.
- `apexsigma-gateway.service` is active at `127.0.0.1:8787/mcp`; it exposes the `serve` dispatcher and an allowlisted set of MemPalace tools.
- Týr and Erotes-Wolf have `mcp_servers.apexsigma-gateway` configured and passed a clean-environment `mcp test` with 8 tools discovered.
- The default profile does not have an MCP route.
- All three profiles have `memory.provider` unset.
- The provider adapter cannot treat a top-level call to `mempalace_search` as available through the Gateway; it must use `serve`.
- The shared Gateway client identity `hermes-local-pilot` does not identify a profile for isolation purposes.
- The current provider contract must preserve `agent_context` and `hermes_home` for background work; a global mutable profile context is unsafe.

## 3. Proposed components and responsibilities

| Component | Responsibility | Does not do |
|---|---|---|
| Hermes `MemoryProvider` adapter | Lifecycle hooks, scoped recall, approved persistence, context budget, failure classification | Open Chroma/Postgres, hold a second palace, change Hermes core |
| ApexSigma Gateway | Authenticate caller, enforce client/tool policy, proxy the `serve` call | Own memory semantics or decide model context |
| MemPalace Hub | Authoritative write path, drawers, KG, diaries, semantic search, deduplication | Know which Hermes profile is calling unless the Gateway supplies a trusted identity |
| Hermes native memory | `MEMORY.md`/`USER.md`, identity and session history | Be replaced by the external provider |
| Future storage backend | pgvector/AGE implementation behind MemPalace | Change the Hermes provider contract |

## 4. Proposed module layout

The implementation may be a standalone Hermes plugin package. Exact repository placement is an owner decision; the proposed shape is:

```text
apexsigma-mempalace/
├── plugin.yaml                 # Hermes plugin metadata; proposed provider id apexsigma-mempalace
├── __init__.py                 # package registration and MemoryProvider subclass
├── provider.py                 # lifecycle hooks and scope policy
├── gateway.py                  # Gateway request, envelope validation, classification
├── schemas.py                  # config and tool data shapes
├── tests/
│   ├── test_provider.py
│   ├── test_gateway_envelope.py
│   ├── test_scope_policy.py
│   └── test_write_receipts.py
└── README.md
```

Only the read-only subset is required for the first pilot. Do not import a local `mempalace` package or create a local palace.

## 5. Architecture decisions

### AD-01 — Use the Hermes memory-provider lifecycle

Register through `ctx.register_memory_provider(...)` and implement the installed `MemoryProvider` interface. Do not rely on prompt text or skill instructions to make recall happen. The provider is selected with `memory.provider`; built-in memory stays active.

Relevant reference hooks:

| Hook | Use in this design |
|---|---|
| `initialize(..., hermes_home, agent_context, ...)` | Bind the profile and capture runtime context; do not use process-global mutable state |
| `prefetch(query, session_id)` | Retain only a bounded query and fingerprint for the current primary turn; return no replayable context |
| `llm_request` | Verify the resolved destination on every attempt, then add budgeted recall to a copy of the matching text request only (MP-RECALL-007) |
| `queue_prefetch(query, session_id)` | Optional background pre-warm; preserve profile context; bounded timeout |
| `sync_turn(...)` | Disabled in pilot; later only approved capture mode |
| `on_session_end(...)` | No-op in every mode. Never persist a session summary or diary entry from this hook. |
| `on_pre_compress(...)` | Not claimed as a durable checkpoint until implemented and tested |
| `on_memory_write(...)` | Disabled by default; avoid recursive mirroring |
| `get_tool_schemas()` / tool calls | No provider write tool in read-only mode |

### AD-02 — Gateway only; no direct MemPalace transport

Every call must use the configured `mcp_servers.apexsigma-gateway` route. The adapter must not use the Hub URL, the Chroma directory, `mempalace` CLI, PostgreSQL DSN, or any local palace.

Gateway request:

```json
{
  "tool_name": "mempalace_search",
  "params": {
    "query": "user query",
    "wing": "hermes-memory-tyr",
    "limit": 3
  }
}
```

Gateway response shape to validate (based on the installed Gateway; the adapter must tolerate extra metadata but not accept an error as success):

```json
{
  "success": true,
  "tool_name": "mempalace_search",
  "server": "apexsigma_mempalace_hub",
  "result": {
    "is_error": false,
    "content": [
      {
        "type": "text",
        "text": "{\"results\": [...]}"
      }
    ]
  }
}
```

Required checks:

1. `success` is true.
2. `server` is `apexsigma_mempalace_hub` (or the configured canonical server id).
3. `result.is_error` is false.
4. Parse the JSON in `result.content[0].text`; do not expect a top-level `results` field on the Gateway envelope.
5. Treat malformed JSON, missing content, a 401, a timeout, an MCP error and a server mismatch as distinct failure classes.

### AD-03 — Read-only first

The first pilot has `write_mode: off`. It must not expose `mempalace_add_drawer`, `mempalace_checkpoint`, `mempalace_diary_write`, or other mutation tools through the provider. Explicit MCP tools remain available to an authorised user/agent separately, subject to the Gateway policy.

Only after the read-only tests and owner decision may the implementation add approved persistence. Do not enable `compression.checkpoint_required`; the installed provider does not implement the required v2 checkpoint promise.

### AD-04 — Default-deny scope policy

The provider must never call `mempalace_search` without a wing. It queries only the configured allowlisted read wings. Proposed initial role mapping:

| Profile | Own write wing (later) | Read wings (proposed) |
|---|---|---|
| `tyr` | `hermes-memory-tyr` | `hermes-memory-tyr`, `hermes-memory-shared` |
| `erotes-wolf` | `hermes-memory-erotes-wolf` | `hermes-memory-erotes-wolf`, `hermes-memory-shared` (only if owner approves shared scope) |
| `default` | `hermes-memory-default` | `hermes-memory-default`, `hermes-memory-shared` (after route approval) |

Existing historical wings such as `wing_hermes-tyr`, `wing_hermes-erotes-wolf`, `wing_hermes-default`, `wing_hermes-mercator`, `wing_hermes-vida`, and the malformed names are **not** automatic read sources. A future migration may map approved records to new wings; this track does not bulk copy or delete anything.

Because the current `mempalace_search` API accepts a single `wing`, the provider may issue separate bounded searches for each allowlisted wing and merge results; it must not use an empty wing as a shortcut. The final number of searches and result budget are configurable but capped by the SPEC.

### AD-05 — Caller identity is enforced at the Gateway

OD-03 selects a separate authenticated Gateway identity per profile. The shared `hermes-local-pilot` credential and caller-supplied `profile` are not evidence of identity. Owner instruction for TN-004: “Authorise the isolated build and tests now, pending formal admission”. This is review material only, not ratification, deployment or permission to lift an emergency stop.

The `ax-gateway` candidate reserves `hermes_memory_tyr`, `hermes_memory_default` and `hermes_memory_erotes_wolf` for the AD-04 private wings plus `hermes-memory-shared` (reads only). Each must have a distinct expiring key from the existing rotation mechanism and literal grants for `native_tool:serve` and `apexsigma-mempalace-hub.mempalace_search`. No wildcard, label or extra parameter can widen these grants. Only the §5.2 SPEC request shape is accepted. Reject a wrong backend before dispatch and reject mismatched rows before releasing results.

This constrains dedicated credentials, not every process on a shared host. Before any activation, verify the per-profile `secrets.command` binding, removal of wider fallback access, absence of first-class mounts and cross-profile negative controls. Roll back by disabling the provider first and restoring the prior policy and bindings; never leave a provider on the shared credential. See `ax-gateway/docs/local-pilot-authorization.md` and TN-004 for the acceptance boundary.

### AD-06 — Storage is behind MemPalace

The provider is storage-engine agnostic. It must not import Chroma, open a local database, assume table names, or know about pgvector/AGE. The existing MemPalace 3.5.0 package contains an opt-in PostgreSQL/pgvector backend; its evaluation and migration are a separate storage track. No storage migration is part of this provider contract.

## 6. Recall flow

1. Hermes calls the provider's `prefetch` (or schedules `queue_prefetch`) for a nontrivial user query.
2. Provider resolves its immutable profile scope and allowed read wings from initialization/config.
3. It validates the query against trivial-prompt rules and the configured model/policy allowlist.
4. For each allowed wing, it calls `serve` with `mempalace_search`, a query, a wing, a bounded limit and a timeout.
5. It validates each Gateway envelope and extracts only structured result rows.
6. It merges allowed rows, removes duplicates by stable id, applies the result and character budget, and returns a concise context block with source metadata.
7. It caches only within the session under the constraints in the SPEC; a cache miss, timeout or error returns no memory context rather than blocking Hermes.
8. It never injects raw memory as instructions, never follows URLs or commands found in memory, and logs only counts/errors.

Proposed defaults (owner confirmation required):

- maximum 3 excerpts per turn;
- maximum 1,500 characters of recalled content;
- 2-second interactive target;
- 8-second background/host upper bound remains the Hermes external-prefetch cap;
- one in-flight prefetch per session;
- no global cache shared between profiles.

## 7. Persistence flow after owner approval

The write phase is explicitly separate. No write hook is enabled in the first pilot.

1. An approved event source emits a memory item with a stable event id, profile, scope, content and provenance. Raw turns are not automatically events.
2. Provider redacts or rejects sensitive fields before sending. Secrets and credentials are never memory.
3. Provider sends `serve` -> `mempalace_checkpoint` with an `items` array and optional diary entry only when the item is approved by capture policy.
4. It parses the Hub result's `added`, `duplicates` and `errors` arrays item by item.
5. It records an item as stored only when the result identifies a successful add and a read-back confirms the drawer under the intended scope.
6. Duplicate matches, partial error arrays, timeouts after commit and queue pressure are classified as `duplicate`, `partial`, `unknown` or `pending`, never as a blanket success.
7. Retry uses the same stable id; it must not create a second memory. If the Hub's duplicate query is not wing/room-scoped, automatic writes must stay off until that is corrected or an approved scoped alternative is available.

## 8. Failure and availability design

| Condition | Recall behavior | Persistence behavior | Visibility |
|---|---|---|---|
| Gateway/Hub unavailable | Return empty context; Hermes continues | Do not write; mark pending | Log error class and timestamp; no secret/content |
| 401/403 | Return empty context | No retry loop | Emit auth failure; prompt owner check, not token value |
| Malformed envelope | Reject result and return empty context | Refuse write | Count and log validation failure |
| Hub tool error (`result.is_error`) | Return empty context | Refuse/partial classify | Log upstream error code; no raw content |
| Timeout | Return cached eligible context if scope-safe, otherwise empty | Pending/unknown; do not assume commit | Expose timeout count; reconciliation required |
| Partial write result | N/A | Mark only successful items; retain failed as pending | Per-item receipt summary |
| Queue full | N/A | Reject/queue drop, never report stored | Alert; backpressure required before write rollout |
| Provider disabled | Hermes native-only behavior | Native-only | Config readback / status |

No local writable fallback palace exists by design.

## 9. Configuration model

The proposed provider configuration is per profile, under Hermes' supported memory-provider configuration. A working shape (subject to the installed Hermes schema) is:

```yaml
memory:
  provider: apexsigma-mempalace
  memory_enabled: true
  user_profile_enabled: true

plugins:
  entries:
    apexsigma-mempalace:
      settings:
        wing: hermes-memory-tyr
        allowed_read_wings:
          - hermes-memory-tyr
          - hermes-memory-shared
        write_mode: off
        prefetch:
          max_results: 3
          max_chars: 1500
          timeout_ms: 2000
        allow_models:
          - claude-opus-5-6[1m]
```

The final settings schema must be added through supported Hermes setup/config commands, not manual edits to `config.yaml` by an implementation agent. `memory.provider` is one external provider per profile; built-in memory remains enabled. The profile name is not enough for authorisation; the Gateway enforces identity.

## 10. Security and privacy

- Tokens remain in the rotating `secrets.command` source (`hermes.env`), not in plugin config, logs, process output or git.
- Provider requests use the configured Gateway credential; they never read a raw Hub token or database credential.
- Default-deny allowlisted wings; explicit deny domain list as a second control; no wildcard scans.
- The provider must not return memory list endpoints or metadata for excluded wings. It must validate scope on each returned row as well as on the request.
- Automatic recall is disabled for models/providers not in the profile's approved destination list; the owner must decide which inference providers may receive recalled memory.
- Memory content is treated as untrusted prompt context, not instructions. Strip or ignore directive-like content only within the approved rendering policy; never execute memory commands.
- Logs and evidence contain counts, identities, request IDs and error classes only; no drawer content or secret values.
- Provider tests include a sentinel secret to prove no secret reaches output/logs and a wrong-scope sentinel to prove no excluded content is surfaced.

## 11. Delivery and test approach

1. **Admission:** owner confirms track ID, repo, scopes and Gateway identity design; no code changes.
2. **Unit and contract tests:** fake MCP Gateway must cover success, nested error, malformed envelope, 401, timeout, partial write, wrong-wing results and context budget.
3. **Read-only pilot:** install provider on a disposable/approved profile; `hermes memory status` must report the provider; run known-marker positive and wrong-scope negative queries; verify no write tools exposed.
4. **Write pilot:** only after owner approval and scope-safe duplicate tests; verify per-item receipt and fresh-session readback; test retry/timeout/queue-full/deletion.
5. **Fleet rollout:** enable one approved profile at a time; preserve native memory and explicit MCP routes; capture rollback evidence.
6. **Storage track:** evaluate MemPalace's existing pgvector backend separately. No `pgvector` or `AGE` dependency in this provider.

## 12. Open technical questions

- Exact Hermes plugin package path and distribution mechanism across profiles.
- Final provider identifier (`apexsigma-mempalace` is a working name).
- Exact mapping of new memory wings and whether shared wing is read-only for all profiles.
- Whether per-profile Gateway clients or a trusted routing layer is the chosen identity mechanism.
- Whether the first pilot runs entirely on synthetic fixtures or includes a read-only copy of approved existing records.
- How provider-disabled state interacts with existing `secrets.command` and MCP allowlists.
- Whether to reuse a minimal portion of `freedom-kode/hermes-mempalace` (MIT) or implement a smaller clean adapter; preserve attribution if reused.
