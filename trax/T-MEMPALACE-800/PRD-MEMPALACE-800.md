# PRD-MEMPALACE-800 — MemPalace Memory Provider Integration and Hardening

**Track:** `T-MEMPALACE-800`

**Status:** `contract-accepted` only on owner sign-off and governed merge (SPEC §1); proposed until then.
**Date:** 2027-01-01  
**Owner:** Sean Steyn  
**Author:** Týr  
**Authority:** Contract admission only. No task start, live change or operational acceptance.

## 1. Executive summary

**Original baseline (2027-01-01, not current state):** Hermes has working explicit MemPalace tools on two of its three profiles, but no profile has MemPalace registered as its external memory provider. All three profiles report `Provider: (none — built-in only)`. Týr and Erotes-Wolf can query the MemPalace Hub through the ApexSigma Gateway; the default profile has no configured Gateway route. Automatic recall, selective persistence, write verification and failure reporting are therefore absent.

This track defines a small ApexSigma-specific Hermes memory provider that uses the existing Hub and Gateway, starts in read-only mode, and only later adds approved, verified persistence. It also defines the minimum hardening needed before automatic memory can be enabled: explicit profile scopes, a trustworthy caller identity, allowlisted read wings, bounded context, visible failures and an owner-controlled rollout.

## 2. Original baseline and evidence

**Adjacent track:** `T-MEMPALACE-700` owns the persistent MemPalace backend and hook-transport contract. This track consumes the existing Hub and Gateway; it does not deploy, migrate or replace the backend.

`T-MEM-800` is a separate reference for namespace and replay semantics, not a second live writer ([Owner Decision Record 001](evidence/OWNER-DECISION-RECORD-001.md) §3.2).

The following is the baseline recorded in `notes/hub01-governance/mempalace-provider-decision.md` and verified on `hub01`:

- Hermes Agent `1.1.2` (2026.9.24), revision `d8778557d325`.
- MemPalace `3.5.0`, served by `apexsigma-mempalace-hub.service` on `127.0.0.1:8771/mcp`.
- ApexSigma Gateway `0.1.0`, served on `127.0.0.1:8787/mcp`; the Gateway authenticates callers and exposes `serve`.
- Profiles considered: `default`, `tyr`, `erotes-wolf`. Mercator is explicitly excluded from this backend; it belongs to the owner's vida work.
- Current `memory.provider` is unset for all three considered profiles; built-in `MEMORY.md` and `USER.md` are enabled.
- `mcp_servers.apexsigma-gateway` is configured for Týr and Erotes-Wolf; the default profile has no MCP server configured.
- A clean-environment `mcp test apexsigma-gateway` connected for Týr and Erotes-Wolf and discovered 8 tools. Erotes-Wolf also emitted `Command helper: applied 1 secret`.
- Six live, scoped searches for known governance markers returned the expected record at rank one (three per connected profile). The default profile was not exercised because it has no Gateway route.
- A negative control using the proposed upstream plugin's default wing `hermes` returned zero results on both connected profiles because that wing does not exist.
- Both connected profiles could enumerate the same 51 wing names, including historical Mercator/vida labels. Three names were unusually long or multiline. This is a metadata exposure finding, not evidence of unrestricted content access. No private content from excluded wings was queried.
- The current Gateway client identity is shared (`hermes-local-pilot`); profile labels alone do not enforce isolation.
- MemPalace 3.5.0 already contains an opt-in PostgreSQL/pgvector backend. Its installed source matched the upstream file by SHA-256. It is not the current storage path and is not a prerequisite for this track.

## 3. Problem statement

Hermes can use MemPalace only when the model deliberately calls an MCP tool, if the relevant profile has a working route and the model chooses to do so. That gives us:

1. **No dependable automatic recall.** Relevant decisions may be absent from the prompt unless the agent remembers to search.
2. **No continuity contract across sessions.** A fresh session does not automatically receive profile-scoped context.
3. **No complete fleet coverage.** The default profile lacks the Gateway MCP route.
4. **No identity-based scope.** A shared Gateway client token can enumerate metadata from unrelated memory areas, including historical Mercator/vida wings.
5. **No verified persistence contract.** An MCP call succeeding does not prove that every item was stored; the Hub returns per-item `added`, `duplicates` and `errors`.
6. **No failure visibility.** A failed write or an unavailable provider can be mistaken for a successful memory operation.
7. **No clear separation of memory types.** Native session history, curated memory, MemPalace drawers, the Knowledge Graph and diaries have different roles.

This is a memory-continuity and trust problem, not a vector-database selection problem.

## 4. Goals

- Provide one external memory-provider integration for each approved Hermes profile, with built-in Hermes memory remaining active alongside it.
- Make scoped MemPalace recall automatic before model inference, with a hard context budget.
- Enforce default-deny memory scopes at the Gateway and in the provider. Mercator/vida and other excluded domains are never automatically read or written.
- Keep the existing single-writer topology: Hermes provider -> ApexSigma Gateway -> MemPalace Hub. No direct database access, local palace, second Hub or independent ingestion process.
- Provide a read-only pilot before any automatic or explicit persistence is enabled.
- Make relevant, approved memories durable with provenance, deduplication and verified receipts.
- Preserve Hermes native conversation history, `SOUL.md`, `AGENTS.md`, `MEMORY.md` and `USER.md` as separate layers.
- Keep the provider storage-engine independent so a later PostgreSQL/pgvector or Apache AGE migration does not require rewriting the Hermes integration.
- Leave Mercator excluded and preserve the existing Erotes-Wolf emergency stop unless the owner separately lifts it.

## 5. Non-goals

- Replacing Hermes `MEMORY.md`, `USER.md`, session history or `SOUL.md`.
- Migrating the current Chroma store to PostgreSQL/pgvector or Apache AGE in this track.
- Adding a new database, vector engine, embedding model, daemon or local memory palace.
- Copying or changing current model defaults, API keys or Gateway credentials.
- Creating a second Gateway, Hub or writer process.
- Enabling raw turn-by-turn transcript capture by default.
- Enabling `compression.checkpoint_required` before a provider implements and proves the required checkpoint contract.
- Lifting Erotes-Wolf's emergency stop or resuming its paused job.
- Admitting Mercator or any vida workload to this backend.
- Claiming hard profile isolation while the Gateway still uses one shared client identity.

## 6. Users and jobs to be done

| User | Job | Desired outcome |
|---|---|---|
| Sean | Ask an agent about a prior decision, preference or project outcome | Relevant, scoped context appears without the agent having to guess where to search |
| Týr | Resume architecture or governance work across sessions | Own decisions and shared knowledge are recallable, with provenance and no cross-profile contamination |
| Erotes-Wolf | Continue creative or personal work | Own memory stays scoped; excluded domains do not enter prompts |
| Default profile | Use the same memory contract when approved | A explicit Gateway route and provider configuration exist before activation |
| Owner/operator | Audit memory behaviour | Recall, writes, skips, failures and scope decisions are visible without storing secrets |

## 7. Functional requirements

| ID | Requirement | Priority |
|---|---|---:|
| FR-01 | Each approved profile SHALL be able to select the MemPalace provider independently, with built-in memory still enabled. | P0 |
| FR-02 | Automatic recall SHALL use only the provider lifecycle path, not ad hoc prompt text injected by the agent. | P0 |
| FR-03 | Every recall query SHALL be bounded by an explicit, default-deny allowlist of read wings; no unscoped search and no wildcard scope. | P0 |
| FR-04 | Mercator, vida and any explicitly excluded memory domain SHALL never be read, written, listed or surfaced by automatic recall. | P0 |
| FR-05 | The provider SHALL use ApexSigma Gateway `serve` for all MemPalace operations; no direct Hub/DB/CLI access. | P0 |
| FR-06 | Recall SHALL return at most three excerpts and at most 1,500 characters per turn; source metadata SHALL be retained as provenance. | P0 |
| FR-07 | Recall SHALL fail open: Hermes continues without memory context when the provider is unavailable, slow or returns an error; the failure SHALL be observable. | P0 |
| FR-08 | Automatic persistence SHALL be disabled in the first pilot; `write_mode: off` SHALL expose no write-capable provider tools. | P0 |
| FR-09 | Where persistence is later enabled, only approved memory events SHALL be written; raw full-turn capture SHALL remain off by default. | P1 |
| FR-10 | A persistence result SHALL be verified per item against Hub `added`/`duplicates`/`errors`; a batch response alone SHALL NOT be treated as success. | P1 |
| FR-11 | Retries and duplicate delivery SHALL be idempotent within the intended scope; an existing duplicate in another scope SHALL NOT suppress a legitimate write. | P1 |
| FR-12 | Each profile SHALL have an enforced caller identity at the Gateway for scope and tool policy; a config-provided profile label alone SHALL NOT be treated as proof. | P0 |
| FR-13 | The provider SHALL preserve native Hermes memory and history; it SHALL NOT replace `MEMORY.md`, `USER.md`, `state.db` or `SOUL.md`. | P0 |
| FR-14 | The provider SHALL not assume or require a direct database connection, local palace or storage-specific schema. | P0 |
| FR-15 | Operators SHALL be able to disable the provider and return to native memory plus explicit MCP tools without losing stored memories. | P0 |
| FR-16 | The system SHALL expose metadata-only metrics and failure states for recall and persistence; secrets and raw memory content SHALL not appear in logs. | P0 |
| FR-17 | The provider SHALL not be enabled on a profile whose Gateway route, scope policy or caller identity has not been verified. | P0 |
| FR-18 | Post-approval write rollout SHALL require successful isolated tests for duplication, partial failure, queue saturation, timeout-after-commit and deletion semantics. | P1 |

## 8. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-01 | Interactive automatic recall target: p95 under 2 seconds after connection warm-up; the host-level external-prefetch timeout remains an upper bound. |
| NFR-02 | Context budget: at most 3 results and 1,500 characters per injected recall, excluding fixed provider wrapper text. |
| NFR-03 | Hermes must remain usable when MemPalace or the Gateway is down; no local writable fallback. |
| NFR-04 | No secret values in logs, errors, tool output, git history or test fixtures. Token loading uses the existing rotating `secrets.command` path. |
| NFR-05 | Provider code must be small, pinned, cross-platform where practical and upgrade-checked against the installed Hermes `MemoryProvider` contract. |
| NFR-06 | The provider must not add an always-running process or a second memory service. |
| NFR-07 | A provider failure must not cause silent loss of an approved write; unresolved writes remain visible as pending or failed. |
| NFR-08 | Provider tests must include negative controls for scope, malformed envelopes, auth failure, timeout, duplicate delivery and partial batch results. |

## 9. Success criteria

The track is successful only when all of the following are evidenced on the admitted implementation and approved profiles:

1. `hermes memory status` for each approved profile shows exactly the intended external provider and built-in memory still enabled.
2. Known-marker recall returns the correct scoped record; a wrong-wing and a denied-domain control return zero.
3. The provider uses only the Gateway `serve` path and rejects a direct local MemPalace route.
4. A malformed Gateway envelope, a 401, an MCP error, a timeout and a partial Hub result each produce a visible, classified outcome; Hermes continues in read-only failure cases.
5. The provider returns no result outside its configured scope, including through error text, metadata or list operations.
6. A post-pilot approved write reports its per-item receipt and a read-back verifies the stored record; a deliberately failed item is not counted as stored.
7. Disabling the provider and restarting a fresh session restores native-only operation without deleting Hub data.
8. No additional database, daemon, local palace or direct credential is introduced.

## 10. Milestones and gates

| Phase | Outcome | Gate |
|---|---|---|
| P0 — Admission and scope | Owner confirms track/repo, memory ownership, wing names and caller identity | No code or config changes; no provider activation |
| P1 — Default route | Default profile has a verified Gateway MCP route using the existing rotating secret mechanism | Explicit owner approval; no automatic memory |
| P2 — Read-only pilot | Provider package and tests exist; isolated profile recalls scoped memories only | No writes; owner accepts scope and budget evidence |
| P3 — Verified persistence | Approved capture events and per-item receipts are implemented and tested | Separate owner decision; no raw transcript capture |
| P4 — Fleet rollout | Approved profiles move one at a time to the provider | Per-profile evidence and rollback check |

## 11. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Shared Gateway token allows cross-profile metadata visibility | Privacy and model-context leakage | Per-profile identity/scope policy at Gateway; default-deny wings; no automatic provider activation until enforced |
| Existing `checkpoint` dedup is not wing/room-scoped | Legitimate memory suppressed or duplicate excerpts leak | Do not enable automatic write until scope-safe behavior is verified; use approved scoped add/search paths in tests |
| Provider returns stale cached recall | Wrong context in unrelated discussion | Bound cache lifetime; invalidate on scope/model/topic changes; require current-query relevance |
| Hidden upstream regression | Working pilot breaks on Hermes update | Pin provider/Hermes versions; contract tests; no private API assumed without a compatibility check |
| Write loss or false success | Missing durable memory | Per-item receipt, readback, pending state and alerting; no silent queue drop |
| Extra latency or context bloat | Slower/expensive turns | Hard timeout/result/character budgets; fail-open recall; model/provider restrictions |
| Storage migration coupling | Provider breaks during pgvector/AGE work | Talk only MCP; storage-engine abstraction; migration separate track |
| Historical transcript wings are mistaken for new memory | Unwanted data in recall | New dedicated wings; old `wing_hermes-*` excluded until explicitly reviewed |

## 12. Owner decisions

[Owner Decision Record 001](evidence/OWNER-DECISION-RECORD-001.md) §3 records the following scope decisions, not contract sign-off or activation. SPEC §10 clarifies OD-08.

| ID | Decision | Outcome | Status |
|---|---|---|---|
| OD-01 | Which profile is the first provider pilot? | `tyr` — already has a Gateway route and verified known-marker recall | APPROVED — 2027-01-01 |
| OD-02 | Exact per-profile memory scopes and shared read-only wings | Default-deny allowlists using the four new dedicated wings; Mercator/vida denied; shared wing read-only for all profiles | APPROVED — 2027-01-01 |
| OD-03 | How caller identity is enforced at the Gateway | Per-profile authenticated Gateway client identity/token with tool and wing allowlists; the shared `hermes-local-pilot` identity is not sufficient | APPROVED — 2027-01-01 |
| OD-04 | Which owner repository owns the provider package and the final track ID/placement? | `ax-mempalace`; `T-MEMPALACE-800` at `trax/T-MEMPALACE-800/` | APPROVED — 2027-01-01 |
| OD-05 | Is automatic capture allowed after the read-only phase? | Only explicitly approved memory events, never raw turns; write phase is a separate owner decision (G3) | APPROVED — 2027-01-01 |
| OD-06 | Should the default profile receive a Gateway route before provider rollout? | Yes; prerequisite for default-profile integration, tracked as TN-MEMPALACE-800-002 | APPROVED — 2027-01-01 |
| OD-07 | Is PostgreSQL/pgvector (or AGE) storage work in scope for this track? | No; storage evaluation stays in a separate storage track | APPROVED — 2027-01-01 |
| OD-08 | Which external inference providers are approved to receive recalled memory? | OpenAI and Anthropic only; absent approval, recall is disabled for that model (MP-RECALL-007) | APPROVED — 2027-01-01 |

## 13. Traceability

Normative requirements, interface details and acceptance tests are in `SPEC-MEMPALACE-800.md`; architecture and implementation boundaries are in `TEK-MEMPALACE-800.md`. The evidence baseline is in `notes/hub01-governance/mempalace-provider-decision.md` and `notes/hub01-governance/WIP.md` (H8–H10).
