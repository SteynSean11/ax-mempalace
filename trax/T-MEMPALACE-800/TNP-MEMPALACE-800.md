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
