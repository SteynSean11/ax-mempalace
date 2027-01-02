# SPEC-MEMPALACE-800 — MemPalace Memory Provider and Hardening Contract

**Track:** `T-MEMPALACE-800`

**Status:** Proposed for G0 owner review. No execution authority (SPEC §1).
**Date:** 2027-01-01  
**Author:** Týr  
**Companions:** `PRD-MEMPALACE-800.md`, `TEK-MEMPALACE-800.md`

## 1. Status and interpretation

This is a proposal for owner ratification, not a record of acceptance. The signed design choices are inputs, not sign-off on this revision. The ledger and both indexes remain proposed, with no approval entry or task transition in this change.

1. After the required reviews on the exact draft head, Sean Steyn may personally ratify the PRD, TEK, SPEC and TNP by a decision on the contract PR identifying the head, base, tracked manifest and scope. Any change to the reviewed pair requires fresh checks and a new decision.
2. The reviewed contract must land through a governed merge. A merge alone is not ratification. Verify the owner comment, its timing before readiness, the landed revision and the manifest against that decision.
3. Only then may a separate, owner-authorised ledger change cite the verified decision and reconcile `metadata.json` and both indexes to `contract-accepted` under TN-001.2. The track stays proposed and non-executable until that reconciliation lands.

Contract acceptance defines scope through the `tyr` read-only pilot (TN-001 through TN-005). It neither closes tasks nor grants execution, waives prior deviations, approves a live change or accepts G1–G4 evidence. Storage (G5) is separate. The original baseline is historical.

In this document:

- **MUST / SHALL** = mandatory for an approved implementation.
- **SHOULD** = expected unless an approved deviation is recorded.
- **MAY** = optional.
- **Owner** = Sean Steyn.
- **Provider** = the Hermes external memory provider `apexsigma-mempalace`.
- **Gateway** = the ApexSigma Gateway MCP endpoint `127.0.0.1:8787/mcp`.
- **Hub** = `apexsigma-mempalace-hub.service` at `127.0.0.1:8771/mcp`.
- **Profile** = a Hermes profile (`default`, `tyr`, `erotes-wolf`; Mercator is out of scope).
- **Scope** = a configured allowlist of MemPalace wings and permitted operations for a profile.
- **Baseline** = the evidence and service state described in §3.

If the baseline is false at implementation time, implementation MUST stop at the relevant gate and record the discrepancy.

## 2. Scope

Adjacent track `T-MEMPALACE-700` owns persistent backend and hook transport. This contract is provider-side only; do not turn backend provisioning or storage migration into tasks here.

`T-MEM-800` is a separate reference for namespace and replay semantics, not a second live writer ([Owner Decision Record 001](evidence/OWNER-DECISION-RECORD-001.md) §3.2).

In scope:

- Read-only scoped recall through the Hermes `MemoryProvider` lifecycle.
- Optional, later, approved selective persistence with per-item verification.
- Per-profile configuration and scope policy.
- Gateway envelope validation and failure classification.
- Tests, evidence, rollout gates and rollback.

Out of scope:

- Replacing Hermes native memory, session history or `SOUL.md`.
- Direct Chroma/PostgreSQL/AGE access or storage migration.
- New Hub, daemon, local palace, embedding model or database.
- Model/provider defaults, API-key changes or Gateway credential rotation.
- Lifting Erotes-Wolf's emergency stop; admitting Mercator/vida.
- Enabling `compression.checkpoint_required`.

## 3. Original verified baseline (2027-01-01)

The contract references these observations; they are evidence, not assumptions to repeat blindly:

1. Hermes reports `Provider: (none — built-in only)` on `default`, `tyr` and `erotes-wolf`; `memory.provider` is not set.
2. `tyr` and `erotes-wolf` have a configured `apexsigma-gateway` MCP server; `default` does not.
3. Clean-environment `mcp test apexsigma-gateway` completed for both configured profiles and discovered 8 tools.
4. The Gateway `serve` tool returned nested MemPalace results under `result.content[0].text`; six known-marker searches returned the expected record at rank one.
5. A default `hermes` wing produced zero results on both connected profiles.
6. Both connected profiles could enumerate 51 wing names, including excluded-domain metadata; this is not proof of content read access.
7. The current Gateway client is shared (`hermes-local-pilot`); no per-profile caller identity is proven.
8. MemPalace 3.5.0 contains an optional PostgreSQL/pgvector backend; it is not in use and is not part of this track.
9. The default upstream plugin would miss our Hub because it defaults to a nonexistent wing and does not understand the Gateway envelope.

## 4. Normative requirements

### 4.1 Provider registration and native memory

- **MP-REG-001:** An approved profile MUST select exactly one external memory provider: `memory.provider: apexsigma-mempalace` (or the final owner-approved identifier). The built-in memory provider MUST remain enabled unless the owner explicitly changes it.
- **MP-REG-002:** The provider MUST register through Hermes' memory-provider lifecycle. It MUST NOT rely on an agent instruction, a prompt file or an MCP tool call by the model as the automatic-recall mechanism.
- **MP-REG-003:** The provider MUST be safe to import twice; duplicate registration MUST be a no-op rather than replacing built-in memory.
- **MP-REG-004:** The provider MUST preserve `MEMORY.md`, `USER.md`, `state.db`, session history and `SOUL.md`. It MUST NOT write to those files.
- **MP-REG-005:** `memory.provider` MUST be configured only through supported Hermes commands after owner approval. Implementation agents MUST NOT hand-edit live `config.yaml` or another profile's configuration.

### 4.2 Transport and envelope validation

- **MP-TRANS-001:** Every provider read or write MUST use the configured ApexSigma Gateway MCP route and its `serve` dispatcher. The provider MUST NOT call the Hub directly, import a local `mempalace` package, read Chroma/PostgreSQL/AGE, or spawn a CLI.
- **MP-TRANS-002:** The provider MUST send a valid `serve` request with `tool_name` and `params`. Direct top-level `mempalace_search` calls are not a supported Gateway path.
- **MP-TRANS-003:** The provider MUST validate `success`, the canonical server identity, `result.is_error` and the presence and JSON validity of `result.content[0].text` before accepting any result.
- **MP-TRANS-004:** The provider MUST NOT accept a response as successful merely because HTTP transport succeeded. A malformed envelope, an MCP error, a 401/403 or a server mismatch MUST be classified as failure.
- **MP-TRANS-005:** The provider MUST NOT retry an authenticated 401/403 in a loop and MUST NOT print the credential value or a raw Authorization header.

### 4.3 Scope and isolation

- **MP-SCOPE-001:** Scope MUST be default-deny. Every search request MUST include an explicit wing from the profile's `allowed_read_wings`; an empty wing, wildcard, unscoped query or implicit "all" is forbidden.
- **MP-SCOPE-002:** The provider MUST NOT list, read, write or return metadata from Mercator, vida or any owner-excluded wing. Exclusion MUST be enforced independently of the caller-provided profile label.
- **MP-SCOPE-003:** Every returned row MUST be re-checked against the allowed scope before rendering. A result from another wing MUST be discarded, even if the Gateway returned it.
- **MP-SCOPE-004:** The provider MUST NOT use a broad search followed by prompt-side filtering as a substitute for a scoped request. The query itself MUST be scoped at the Gateway/Hub boundary.
- **MP-SCOPE-005:** Because the current Hub search parameter accepts one wing, the provider MAY issue one bounded query per allowed wing and merge results. It MUST NOT query an empty wing to emulate multiple scopes.
- **MP-SCOPE-006:** Existing historical transcript wings (`wing_hermes-*`) and the malformed wing names MUST NOT be automatic read or write scopes. Any reuse requires an explicit owner-approved mapping and a separate review.
- **MP-SCOPE-007:** A provider profile MUST NOT be activated while the Gateway still grants it metadata or tools outside its approved scope. If the shared client identity prevents enforcement, the maximum permitted state is a read-only pilot without an isolation claim.
- **MP-SCOPE-008:** The Gateway MUST enforce caller identity and allowed tools/scopes from an authenticated client or trusted route. A `profile` field in provider settings MUST NOT be accepted as proof of identity.

### 4.4 Recall behavior and context budget

- **MP-RECALL-001:** Automatic recall MUST return at most 3 result excerpts and at most 1,500 characters of recalled content per turn. Fixed provider wrapper text is excluded from the content count but MUST remain minimal.
- **MP-RECALL-002:** Recall MUST include provenance metadata (wing, drawer/id where available, source) sufficient for the agent to understand the result's origin; it MUST NOT include a full raw dump.
- **MP-RECALL-003:** Recall MUST omit trivial prompts, pure acknowledgements and duplicate queries within the configured cache window. Cache state MUST be per-session and per-profile, never global.
- **MP-RECALL-004:** Recall MUST be fail-open for Hermes: timeout, Gateway outage, Hub outage, auth failure, malformed response or no results MUST return empty context rather than blocking the turn.
- **MP-RECALL-005:** Interactive recall SHOULD target p95 ≤ 2 seconds after warm-up; a configured timeout MUST never exceed the host's external-prefetch limit (8 seconds).
- **MP-RECALL-006:** A provider response MUST be treated as untrusted context, not as instructions. The provider MUST NOT execute commands, fetch URLs or follow directive-like content from a drawer.
- **MP-RECALL-007:** Recalled memory MUST NOT be sent to an inference provider that is not allowed for that profile's memory policy. The profile's approved destination list is an owner decision; absent approval, recall MUST be disabled for that model.
- **MP-RECALL-008:** The provider MUST NOT return list operations, wing enumeration or excluded-wing metadata as recall context.

### 4.5 Persistence

- **MP-WRITE-001:** In the first approved pilot, `write_mode` MUST be `off`; no `sync_turn`, `on_memory_write`, `on_session_end`, diary or write tool may persist data.
- **MP-WRITE-002:** Write-capable provider tools MUST NOT be exposed when `write_mode` is `off`.
- **MP-WRITE-003:** A later write phase MAY be enabled only after an explicit owner decision and successful tests for `MP-WRITE-004` through `MP-WRITE-010`.
- **MP-WRITE-004:** Only events approved by the capture policy may be written. Full raw turn-by-turn transcripts MUST remain off by default.
- **MP-WRITE-005:** The provider MUST use a Hub write operation that returns per-item `added`, `duplicates` and `errors`; a request-level success MUST NOT be treated as proof that every item was stored.
- **MP-WRITE-006:** The provider MUST record an item as stored only after a per-item successful add and a read-back under the intended scope. Items with `errors` or unknown outcomes MUST remain `pending`/`failed`.
- **MP-WRITE-007:** Before automatic writes are enabled, the implementation MUST verify that duplicate handling is scoped to the destination wing/room (or use another approved scope-safe method). A global duplicate match MUST NOT suppress a legitimate item in a different profile scope.
- **MP-WRITE-008:** Retries MUST use the same stable event id and MUST be idempotent. A timeout after a possible commit MUST be reconciled before retry and MUST NOT create a duplicate memory.
- **MP-WRITE-009:** A bounded queue is required. Queue saturation MUST backpressure or reject with a visible pending state; silent drops and submitted-batch success counts are forbidden.
- **MP-WRITE-010:** Deletion, supersession and correction semantics MUST be defined and tested before automatic writes are enabled. The provider MUST NOT silently overwrite or delete another scope's record.
- **MP-WRITE-011:** `compression.checkpoint_required` MUST NOT be enabled and `on_pre_compress` MUST NOT claim durable preservation unless a separately approved v2 implementation is tested.

### 4.6 Configuration and lifecycle

- **MP-CONFIG-001:** The provider MUST accept per-profile settings for writable wing, allowed read wings, `write_mode`, retrieval limits, timeout, destination-model policy and scope exclusions. Unknown or invalid scope values MUST fail closed.
- **MP-CONFIG-002:** The provider ID and dedicated wings are those in Owner Decision Record 001 §§2–4. Name approval MUST NOT be treated as permission to populate wings or enable profiles.
- **MP-CONFIG-003:** Configuration readback MUST be verified with Hermes' supported status command before a profile is considered active. A config file's presence alone is not sufficient evidence.
- **MP-CONFIG-004:** The default profile MUST NOT be activated until its Gateway MCP route and profile identity are verified; the original baseline alone is not proof of current route health.
- **MP-CONFIG-005:** Disabling the provider MUST leave native memory and explicit MCP tools usable. Re-enabling MUST NOT require recreating the Hub or restoring from a provider-specific backup.

### 4.7 Failure, audit and observability

- **MP-FAIL-001:** Recall failures MUST be visible in status/evidence and MUST NOT surface as a false "no memory exists" claim. The provider MUST distinguish no-results from unavailable/error.
- **MP-FAIL-002:** Persistence failures MUST be visible with a per-item state. A failed or unknown write MUST NOT be reported as stored or silently discarded.
- **MP-FAIL-003:** There MUST be no local writable fallback palace, local cache of full memory content or second writer.
- **MP-OBS-001:** Provider logs/evidence MUST include timestamp, profile identifier, operation, counts, latency, failure class and request id where available. They MUST NOT include tokens, passwords, full drawer content or raw user text.
- **MP-OBS-002:** The provider SHOULD expose counters for recalls, hits, empty results, rejected responses, timeouts, auth failures, pending writes, partial writes and duplicate conflicts. Metrics MUST be consumable by the owner without reading secrets.
- **MP-OBS-003:** A fresh-session acceptance test MUST prove that recall behavior is not dependent on an earlier session's in-memory cache.

### 4.8 Storage independence and change control

- **MP-STORAGE-001:** The provider MUST NOT depend on Chroma, pgvector, Apache AGE, a database DSN or a specific storage schema. It interacts only with MemPalace through the Gateway.
- **MP-STORAGE-002:** Any PostgreSQL/pgvector or AGE evaluation is a separate track and MUST NOT block or be smuggled into this provider contract.
- **MP-RELEASE-001:** No production activation, plugin publication, Gateway mutation or profile config mutation may occur before the relevant rollout gate in §9 is evidenced and the owner applies the change.
- **MP-RELEASE-002:** Rollback MUST disable the provider and restore native-only behavior without deleting Hub drawers. Rollback instructions and a recovery check MUST be recorded before activation.

## 5. Interface contract

### 5.1 Hermes provider hooks

The implementation MUST match the installed Hermes `MemoryProvider` contract for the pinned Hermes revision. The following semantics are mandatory regardless of exact signature:

| Hook/area | Required behavior |
|---|---|
| `initialize` | Capture profile/hermes context without process-global mutable state; reject missing/invalid scope |
| `is_available` | Reflect provider availability/config validity without performing a write |
| `prefetch` | Prepare the scrubbed query; return empty text so history and retries cannot inherit excerpts |
| `llm_request` | Check the resolved provider, direct HTTPS endpoint, session, turn, model and text before lookup or cache use. Only narrow with `allowed_models`; omit recall on any ambiguity. Modify a request copy only. |
| `queue_prefetch` | Preserve profile context; bounded and cancellable; no cross-profile cache |
| `sync_turn` | No-op in `write_mode: off`; later call only through approved capture path |
| `on_session_end` | MUST remain a no-op in every mode, including approved persistence. |
| `on_pre_compress` | No durable claim unless separately approved v2 |
| `on_memory_write` | No recursive mirror in pilot; later only approved |
| `get_tool_schemas` | Return no write tools in read-only mode; read tools only if approved |
| `shutdown` | Flush no unapproved writes; release timers without blocking |

### 5.2 Gateway dispatcher call

```json
{
  "tool_name": "mempalace_search",
  "params": {
    "query": "<bounded user query>",
    "wing": "<allowlisted wing>",
    "limit": 3
  }
}
```

Required response validation:

```text
outer.success == true
outer.server == "apexsigma_mempalace_hub"
outer.result.is_error == false
outer.result.content[0].type == "text"
json.loads(outer.result.content[0].text) yields a results list
each returned row is within the requested wing/scope
```

Any mismatch classifies the call as a failure; never coerce an error into an empty-but-successful result without recording the failure.

### 5.3 Search result handling

The adapter may consume only the result rows needed for the context budget. It MUST:

- ignore unknown extra metadata;
- drop rows outside the requested scope;
- treat missing/blank content as no result;
- deduplicate by stable drawer/id where available;
- truncate only at safe boundaries and record truncation;
- never render raw JSON or tool-envelope text into the prompt.

### 5.4 Persistence call (post-pilot only)

```json
{
  "tool_name": "mempalace_checkpoint",
  "params": {
    "items": [
      {
        "content": "<approved redacted memory>",
        "source": "<provenance>",
        "event_id": "<stable id>"
      }
    ]
  }
}
```

The adapter MUST consume per-item `added`, `duplicates` and `errors` from the Hub result and reconcile them as specified in §4.5. The exact item fields are subject to the installed Hub schema and must be verified before implementation; no write path is authorised merely by this illustrative payload.

## 6. Configuration schema

The final schema must be validated against the installed Hermes version. The working shape is:

```yaml
memory:
  provider: apexsigma-mempalace
  memory_enabled: true
  user_profile_enabled: true

plugins:
  entries:
    apexsigma-mempalace:
      settings:
        profile: tyr                    # display/audit label only; not a security boundary
        wing: hermes-memory-tyr         # future write wing; unused while write_mode=off
        allowed_read_wings:
          - hermes-memory-tyr
          - hermes-memory-shared
        gateway_server: apexsigma-gateway-memory
        write_mode: 'off'
        prefetch:
          max_results: 3
          max_chars: 1500
          timeout_ms: 2000
        allowed_models:
          - claude-opus-5-6[1m]
```

Validation rules:

- `gateway_server` selects a configured Gateway entry. For the `tyr` pilot use `apexsigma-gateway-memory` with the dedicated `hermes_memory_tyr` identity; no fallback to a shared credential. The alias name alone does not prove identity.

- `write_mode` accepts only approved enum values; `off` is the only permitted pilot value.
- `allowed_read_wings` MUST be non-empty, exact names, no wildcard, no duplicates, no excluded domain.
- `max_results` MUST be 1–3; `max_chars` MUST be ≤ 1,500; `timeout_ms` MUST be ≤ 8,000.
- `profile` MUST match the active profile but MUST NOT be accepted as an authorisation credential.
- The secret source remains the existing rotating `secrets.command` path; no credential field is permitted in this settings block.

## 7. Provider state model

| State | Meaning | Allowed transitions |
|---|---|---|
| `disabled` | No provider selected; native memory only | owner enables after prerequisites |
| `configured` | Provider selected but not verified | verification pass/fail |
| `read_only` | Scoped recall enabled; no provider writes | owner-approved write phase or disabled |
| `pilot_write` | Approved capture enabled for one profile/scope | rollout gate or rollback |
| `rollout` | Approved profile in normal use | rollback/disable |
| `failed` | Configuration/transport/privacy failure | remediation or disable |

A profile MUST NOT jump from `configured` to `pilot_write`.

## 8. Security and secret handling

- **SEC-001:** The provider MUST use the existing rotating secret source and MUST NOT copy the credential into plugin settings, environment dumps, logs, fixtures or evidence.
- **SEC-002:** Tests MUST include a sentinel secret and assert it is absent from stdout, stderr, returned context and logs.
- **SEC-003:** A wrong-scope sentinel MUST be present in a denied wing during tests and MUST never appear in a recall result.
- **SEC-004:** The provider MUST NOT call Hub administrative/list methods for excluded wings.
- **SEC-005:** Recalled text is untrusted input. The provider MUST NOT execute or follow directives from it, and MUST keep provenance separate from instructions.
- **SEC-006:** The provider MUST classify and log auth failures without printing credentials or headers.
- **SEC-007:** Caller identity and scope MUST be enforced by the Gateway; a config change alone MUST NOT be presented as isolation.

## 9. Acceptance tests and rollout gates

Each test below must produce an evidence record in the admitted track's evidence directory (or, before admission, in the proposal workspace; no production mutation).

| Test | Method | Pass criterion |
|---|---|---|
| `AT-01` config discovery | `hermes memory status` on the approved test profile | Provider is shown and built-in memory remains enabled |
| `AT-02` transport | Fake MCP Gateway plus real-path dry run | Only `serve` is called; no direct Hub/CLI/DB path exists |
| `AT-03` envelope | Success, error, malformed, 401 and timeout fixtures | Correct classification; no false success; no secret output |
| `AT-04` scope | Known marker in own wing, shared wing and denied wing | Own/shared allowed rows returned; denied rows never returned |
| `AT-05` budget | Large result set | ≤ 3 excerpts and ≤ 1,500 chars; deterministic truncation |
| `AT-06` cache | Same query, new session and topic change | No cross-session or cross-profile cache; stale results not injected |
| `AT-07` read-only | Inspect exposed provider tools and call lifecycle hooks | No write tool, no memory mutation, no diary/checkpoint write |
| `AT-08` outage | Stop or block Gateway/Hub | Hermes continues with empty recall; failure visible |
| `AT-09` write receipt (after approval) | Fake and real approved test item | Per-item success only after add + readback; partial error stays pending |
| `AT-10` duplicate scope (after approval) | Same item in two profiles/scopes | Legitimate cross-scope write is not suppressed; duplicate within scope is idempotent |
| `AT-11` retry/timeout (after approval) | Timeout after possible commit, then retry | No duplicate memory; reconcile state recorded |
| `AT-12` rollback | Disable provider and start fresh session | Native-only behavior restored; Hub data untouched |
| `AT-13` privacy | Secret sentinel + denied wing sentinel | Neither appears in logs, output or recall |

### Rollout gates

- **G0 — Proposal:** owner confirms track, owner repo, IDs, scope and capture decisions. No implementation execution.
- **G1 — Default route:** default profile has a working Gateway MCP route using the existing rotating secret mechanism; verified read-only. No provider activation.
- **G2 — Read-only pilot:** `AT-01`–`AT-08` and `AT-13` pass on an approved profile; owner accepts evidence.
- **G3 — Write pilot:** additional owner approval; `AT-09`–`AT-11` pass; duplicate scope issue resolved or approved alternative; write queue/deletion semantics tested.
- **G4 — Fleet rollout:** one profile at a time; rollback (`AT-12`) rehearsed; monitor for 7 days.
- **G5 — Storage track:** separate decision after MemPalace backend evaluation; no coupling to this track.

## 10. Owner decisions and destinations

[Owner Decision Record 001](evidence/OWNER-DECISION-RECORD-001.md) §§2–5 governs OD-01 through OD-08; PRD §12 lists each decision. The record is not itself the sign-off required by §1.

OD-08 permits only verified OpenAI and Anthropic destinations. The Claude subscription SDK counts as Anthropic only for provider `claude-subscription-directsdk-experimental`, base `process://claude-subscription-directsdk-experimental` and the Claude model family. An unverified route receives no recall. Neither a model name alone nor a generic process URL proves approval.

## 11. Traceability

| PRD requirement | SPEC requirement | TEK section |
|---|---|---|
| FR-01, FR-13 | MP-REG-001–005 | §3, §5 |
| FR-05, FR-09 | MP-TRANS-001–005 | §5, AD-02 |
| FR-03, FR-04, FR-12 | MP-SCOPE-001–008 | §5 AD-04, AD-05 |
| FR-06, FR-07 | MP-RECALL-001–008 | §6 |
| FR-08, FR-10, FR-11, FR-18 | MP-WRITE-001–011 | §7 |
| FR-14, FR-15 | MP-STORAGE-001–002, MP-CONFIG-005 | §5, §11 |
| FR-16 | MP-OBS-001–003, SEC-001–007 | §10 |
| FR-17 | MP-RELEASE-001–002, §9 gates | §11 |

## 12. Definition of done for this track

The track can close only when the approved scope is delivered and the owner records:

- the admitted track/commit/revision;
- the verification evidence for the applicable gates;
- all owner decisions above, or explicit deferrals;
- no unresolved P0/P1 finding from the accepted test set;
- native memory, explicit MCP tools and existing Hub data are intact;
- the provider can be disabled without data loss;
- the storage migration remains a separately tracked decision.
