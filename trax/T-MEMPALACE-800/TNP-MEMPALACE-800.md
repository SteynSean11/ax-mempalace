# TNP-MEMPALACE-800: MemPalace Hermes Memory Provider Integration and Hardening

## 1. High-Level Objective

Add a scoped, read-only-first Hermes memory provider that uses the existing MemPalace Hub through ApexSigma Gateway, then add approved verified persistence without changing Hermes native memory or the storage backend.

## 2. "Done Means Done" Criteria

- [ ] **Contract accepted**: the PRD, TEK, and SPEC are reviewed through Trax.
- [ ] **Scope safe**: every recall uses a default-deny allowlist; Mercator/vida and excluded wings cannot be read, written, listed or surfaced.
- [ ] **Read-only pilot proven**: automatic recall works within the context budget and fails open with visible errors; no provider write tools are exposed.
- [ ] **Persistence proven before enablement**: approved selected events produce per-item receipts, readback, scoped idempotency and no silent drops.
- [ ] **Rollback proven**: disabling the provider restores native memory and explicit MCP tools without deleting Hub data.

**Gates**

- G0: owner confirms track ID/repository, provider identifier, wing names, memory scopes, caller identity method and capture policy. No provider activation.
- G1: default profile has a verified Gateway MCP route using the existing rotating secret mechanism. No automatic memory.
- G2: read-only pilot passes scope, budget, failure and privacy tests; no writes.
- G3: owner separately approves persistence after duplicate, retry, queue and deletion tests pass.
- G4: approved profiles roll out one at a time with rollback evidence.

## 3. Required Specs

- **PRD**: [PRD-MEMPALACE-800.md](PRD-MEMPALACE-800.md)
- **TEK**: [TEK-MEMPALACE-800.md](TEK-MEMPALACE-800.md)
- **SPEC**: [SPEC-MEMPALACE-800.md](SPEC-MEMPALACE-800.md)
- **Governance**: SPEC-TRAX-GOV-001.md
- **Adjacent track**: [T-MEMPALACE-700](../T-MEMPALACE-700/index.md) owns the persistent backend and hook-transport contract. This track consumes the existing Hub and Gateway; it does not deploy, migrate or replace the backend.

## 4. Task Breakdown
- [ ] [TN-MEMPALACE-800-001] **Freeze the provider contract and owner scope**: Record OD-01 to OD-08, final provider ID, memory wing names, caller identity method, approved destination models and capture policy; no implementation changes. `depends_on: []`
- [ ] [TN-MEMPALACE-800-002] **Close the default-profile Gateway prerequisite**: Add or verify the default profile's apexsigma-gateway MCP route through the existing rotating secret mechanism and prove `mcp test`; do not activate the provider. `depends_on: [TN-MEMPALACE-800-001]`
- [ ] [TN-MEMPALACE-800-003] **Implement the read-only provider**: Package apexsigma-mempalace with Gateway serve transport, envelope validation, default-deny scoped recall, context bounds and no write tools. `depends_on: [TN-MEMPALACE-800-001]`
- [ ] [TN-MEMPALACE-800-004] **Enforce profile scope at the Gateway**: Give approved profiles authenticated identities with tool and wing allowlists; prove one allowed and one denied scope. `depends_on: [TN-MEMPALACE-800-001]`
- [ ] [TN-MEMPALACE-800-005] **Prove the read-only pilot**: Run AT-01 to AT-08 and AT-13 on the approved profile; verify recall, failure, privacy, no writes and rollback. `depends_on: [TN-MEMPALACE-800-002, TN-MEMPALACE-800-003, TN-MEMPALACE-800-004]`
- [ ] [TN-MEMPALACE-800-006] **Implement verified persistence**: Add approved selective capture with per-item receipts, readback, scoped idempotency, retry reconciliation, queue backpressure and deletion semantics; keep raw turns and compression checkpoints off. `depends_on: [TN-MEMPALACE-800-005]`
- [ ] [TN-MEMPALACE-800-007] **Roll out and prove rollback**: Enable approved profiles one at a time, verify scoped recall and denied controls, monitor, and prove provider disable restores native-only behaviour without deleting Hub data. `depends_on: [TN-MEMPALACE-800-006]`
## 5. Notes & Context

- Proposed track only; no execution, configuration or production-change authority is implied.
- `T-MEMPALACE-700` remains a separate track and is not closed, amended or carried by this proposal.
- Storage migration to PostgreSQL/pgvector or Apache AGE is out of scope for this track.

## 6. Operational subtask checklist

**First milestone: accepted read-only recall on `tyr`.** Stop there until the owner separately approves a write pilot. Embedding benchmarks and backend changes are not prerequisites.

Decimal IDs are checklist items under the linked TaskNotes. Use the parent ID in §4 for Trax authorisation, dependencies and status. Tick a subtask only with a dated, redacted evidence reference. A merge proves neither deployment nor live acceptance. This plan grants no execution authority.

### A. Ratify the contract and land the read-only provider

**[001 · Contract and scope](TN-MEMPALACE-800-001.md) — G0**

- [ ] `TN-MEMPALACE-800-001.1` Separate the signed OD-01–OD-08 record from the #13 implementation and land it on `beta`. Verify the provider ID, wing names, exclusions, caller identities, capture limits and approved destinations against the Trinity.
- [x] `TN-MEMPALACE-800-001.2` Obtain explicit owner ratification of the reviewed PRD, TEK and SPEC revision through Trax. Reconcile `metadata.json` and `index.md` with that decision; keep live approvals separate. — 2027-01-02 owner instruction; metadata.json/index.md approved; G2 evidence record.

After 001, the default route, provider CI and Gateway preparation can proceed independently. All three must pass before 005.

**[002 · Default Gateway route](TN-MEMPALACE-800-002.md) — G1**

- [ ] `TN-MEMPALACE-800-002.1` Extract the default-profile evidence from the [#14 stack](https://github.com/SteynSean11/ax-mempalace/pull/14) and land it separately from the fixture harness. Reconcile its earlier G0 note with the signed decision without rewriting historical results.
- [ ] `TN-MEMPALACE-800-002.2` Verify the clean-environment `hermes -p default mcp test apexsigma-gateway` receipt. Confirm tool discovery via the rotating secret helper, no inherited token and no provider activation. Repeat if the route changed.

**[003 · Read-only provider](TN-MEMPALACE-800-003.md)**

- [ ] `TN-MEMPALACE-800-003.1` Resolve [#13's CI gap](https://github.com/SteynSean11/ax-mempalace/pull/13#issuecomment-8304336247) using the existing Linux jobs in `.github/workflows/ci.yml` only. Pin the Hermes test dependency, run `python -m unittest discover -s hermes_plugin/apexsigma-mempalace/tests`, `ruff check hermes_plugin/` and `ruff format --check hermes_plugin/`. Fail on zero tests.
- [ ] `TN-MEMPALACE-800-003.2` On Linux, run `python hermes_plugin/tests/route_smoke.py` once with `host` and once with `in_process`. Record the tested revisions and prove an unapproved destination receives no recall and AT-07 exposes no writes.
- [ ] `TN-MEMPALACE-800-003.3` Merge #13 before #14. Restack #14 on the merged base, verify 002 evidence is intact and requeue the fixture change. Verify CI, Security and MAR on each new head and satisfy the repository's merge rules.
- [ ] `TN-MEMPALACE-800-003.4` Verify the closure records for 001 and 002 and submit 003 for closure against its merged test evidence. Do not count the #14 fixture harness as live G2 proof.

### B. Prove live read-only recall

**[004 · Gateway isolation](TN-MEMPALACE-800-004.md) — owner-applied**

- [x] `TN-MEMPALACE-800-004.1` Preserve the current Gateway revision and policy for rollback. Have the owner deploy [ax-gateway #111](https://github.com/SteynSean11/ax-gateway/pull/111) (`0618798`) or a reviewed successor. Verify the running process uses the scoped build before adding clients. — 2027-01-02; `evidence/TN-MEMPALACE-800-004-GATEWAY-ISOLATION-EVIDENCE.md`; old deployment and config backups retained.
- [x] `TN-MEMPALACE-800-004.2` Provision `hermes_memory_tyr` through the approved rotation mechanism. Grant only `serve` and Hub search for `hermes-memory-tyr` and `hermes-memory-shared`. Rule out fallback to the shared pilot credential or a direct Hub route. — 2027-01-02; `TN-MEMPALACE-800-004-GATEWAY-ISOLATION-EVIDENCE.md`.
- [x] `TN-MEMPALACE-800-004.3` Have the owner arrange benign own/shared markers outside the read-only provider. Record allowed reads, a rejected peer-wing request and rejected listing and mutation tools. Use synthetic controls, not excluded content. — 2027-01-02; `TN-MEMPALACE-800-004-GATEWAY-ISOLATION-EVIDENCE.md` and `TN-MEMPALACE-800-005-G2-LIVE-EVIDENCE.md`.
- [ ] `TN-MEMPALACE-800-004.4` Recheck after credential rotation. Rehearse policy rollback and verify revoked access stays denied. Confirm the approved read-only policy is in force before the pilot.

**[005 · `tyr` pilot](TN-MEMPALACE-800-005.md) — G2**

- [ ] `TN-MEMPALACE-800-005.1` Confirm 002–004 are complete and obtain owner approval for the pilot revision and scope. Install and enable `apexsigma-mempalace` on `tyr` only, with native memory on and `write_mode: off`. Verify a direct OpenAI or Anthropic route; disable recall for unverified destinations. — 2027-01-02 live pilot evidence recorded in `TN-MEMPALACE-800-005-G2-LIVE-EVIDENCE.md`; predecessor closure reconciliation remains open.
- [x] `TN-MEMPALACE-800-005.2` Record AT-01–AT-04: provider discovery, Gateway-only transport, envelope handling and live own/shared recall with a denied peer control. Distinguish fixture results from live observations. — 2027-01-02; `TN-MEMPALACE-800-005-G2-LIVE-EVIDENCE.md`.
- [x] `TN-MEMPALACE-800-005.3` Record AT-05–AT-08 and AT-13: at most three excerpts and 1,500 characters, isolated cache, no writes, visible failure with empty recall during a pilot-only outage, and no secret or denied marker in output or logs. — 2027-01-02; `TN-MEMPALACE-800-005-G2-LIVE-EVIDENCE.md` and JSON evidence.
- [ ] `TN-MEMPALACE-800-005.4` Disable the provider and start a fresh session. Verify native memory and explicit MCP tools still work and Hub data is unchanged. Submit the live evidence for owner G2 acceptance; keep writes off.

### C. Verify persistence after G2

**[006 · Approved events](TN-MEMPALACE-800-006.md) — G3**

- [ ] `TN-MEMPALACE-800-006.1` Obtain separate owner approval for test events, destination scope, cleanup and the wing/room-scoped duplicate method. Keep raw turns and compression checkpoints off. Record the decision against [#15](https://github.com/SteynSean11/ax-mempalace/pull/15); merge consent is not write consent.
- [ ] `TN-MEMPALACE-800-006.2` Reproduce restart with a pending item and an uncertain commit. Prove receipts and pending work can be reconciled by stable event ID without silent loss or replay. Block activation if process-local state is the only record.
- [ ] `TN-MEMPALACE-800-006.3` Pass fixture tests for partial failure, scoped duplicates, timeout, queue saturation, correction and deletion. Restack #15 on the read-only base. Verify exact-head CI, Security and MAR before merging with writes off by default.
- [ ] `TN-MEMPALACE-800-006.4` For the authorised pilot only, have the owner grant scoped add/get/delete via Gateway. Run live AT-09–AT-11: verify each add by readback, preserve failed or unknown outcomes, test same-scope retry and cross-scope independence, and reconcile timeout before retry.
- [ ] `TN-MEMPALACE-800-006.5` Verify backpressure and scoped correction/deletion on approved test items only. Revoke temporary grants and confirm denial. Record G3 acceptance and the approved rollout mode before enabling persistent capture.

### D. Roll out and close

**[007 · Rollout and rollback](TN-MEMPALACE-800-007.md) — G4**

- [ ] `TN-MEMPALACE-800-007.1` Obtain the owner's profile order and permitted mode per profile. Keep Erotes-Wolf ESTOP intact and Mercator/vida excluded. Activate one approved profile at a time.
- [ ] `TN-MEMPALACE-800-007.2` For each profile, record provider status, allowed recall and denied controls. Rehearse AT-12 in a fresh session: native-only memory and explicit MCP tools work, Hub data remains intact. Stop expansion on failure.
- [ ] `TN-MEMPALACE-800-007.3` Monitor for seven days. Record recall errors, latency, privacy failures and any pending writes without logging memory content. Investigate regressions before proceeding.
- [ ] `TN-MEMPALACE-800-007.4` Reconcile parent TaskNotes, §4, the manifest and ledger against landed revisions and gate evidence. Resolve all P0/P1 findings and submit the [SPEC §12](SPEC-MEMPALACE-800.md) closure record, including explicit deferrals, for owner acceptance.
