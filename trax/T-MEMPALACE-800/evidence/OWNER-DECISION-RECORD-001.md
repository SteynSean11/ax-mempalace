# Owner Decision Record 001 — T-MEMPALACE-800

**Track:** `T-MEMPALACE-800` (proposed)  
**Date:** 2027-01-01  
**Author:** Týr (prepared for owner sign-off)  
**Status:** SIGNED — owner approved 2027-01-01 (G0 decisions; T-MEM-800 route distinction confirmed)

> Signed by the owner on 2027-01-01. This record records the approved decisions below; it does not itself configure, deploy or publish anything, and does not by itself ratify the PRD, SPEC or TEK.

## 1. Purpose

Freeze the owner decisions required at G0 for the proposed MemPalace Hermes memory provider (TN-MEMPALACE-800-001). No approval is recorded below except where the owner explicitly confirmed it.

## 2. Approved owner positions

| Item | Approved position | Basis |
|---|---|---|
| OD-04 owner repository and final track ID/placement | `ax-mempalace`; `T-MEMPALACE-800` at `trax/T-MEMPALACE-800/` | Owner confirmed 2027-01-01; collision check (§6) |
| Provider identifier | `apexsigma-mempalace` | Owner confirmed 2027-01-01 |

These positions are recorded as approved in the owner sign-off in §7. They do not authorise deployment or production configuration by themselves.

## 3. Owner decisions OD-01 to OD-08

The owner approved the proposal/recommendation for OD-01 to OD-08 on 2027-01-01; the recorded exceptions and open item are in the sign-off block.

| ID | Decision needed | Approved decision | Status |
|---|---|---|---|
| OD-01 | Which profile is the first provider pilot? | `tyr` — already has a Gateway route and verified known-marker recall | APPROVED — 2027-01-01 |
| OD-02 | Exact per-profile memory scopes and shared read-only wings | Default-deny allowlists using the four new dedicated wings; Mercator/vida denied; shared wing read-only for all profiles | APPROVED — 2027-01-01 |
| OD-03 | How caller identity is enforced at the Gateway | Per-profile authenticated Gateway client identity/token with tool and wing allowlists; the shared `hermes-local-pilot` identity is not sufficient | APPROVED — 2027-01-01 |
| OD-04 | Which owner repository owns the provider package and the final track ID/placement? | `ax-mempalace`; `T-MEMPALACE-800` at `trax/T-MEMPALACE-800/` | APPROVED — 2027-01-01 |
| OD-05 | Is automatic capture allowed after the read-only phase? | Only explicitly approved memory events, never raw turns; write phase is a separate owner decision (G3) | APPROVED — 2027-01-01 |
| OD-06 | Should the default profile receive a Gateway route before provider rollout? | Yes; prerequisite for default-profile integration, tracked as TN-MEMPALACE-800-002 | APPROVED — 2027-01-01 |
| OD-07 | Is PostgreSQL/pgvector (or AGE) storage work in scope for this track? | No; storage evaluation stays in a separate storage track | APPROVED — 2027-01-01 |
| OD-08 | Which external inference providers are approved to receive recalled memory? | OpenAI and Anthropic only; absent approval, recall is disabled for that model (MP-RECALL-007) | APPROVED — 2027-01-01 |

### 3.1 Document mapping

Proposal commit `15ee8f5` aligns OD-04 to owner repository plus final track ID/placement and OD-08 to approved external inference providers, matching SPEC §10.

### 3.2 Other G0 items outside OD-01..OD-08

| Item | Proposal | Status |
|---|---|---|
| Final provider identifier | `apexsigma-mempalace` | APPROVED — 2027-01-01 |
| Reconciliation with `T-MEM-800` (ax-trax central-memory Gateway/Omega contract) | Confirm this provider is a distinct route, or reconcile before implementation | APPROVED — 2027-01-01: T-MEMPALACE-800 remains distinct. Omega has been replaced by MemPalace in essence; T-MEM-800 is a reusable reference for server-derived four-field namespace, idempotency and replay rules. |
| Wing names | See §4 | APPROVED via OD-02 — 2027-01-01 |

## 4. Wing names

Approved new dedicated wings (OD-02, 2027-01-01; not populated until a later write-phase decision):

- `hermes-memory-default`
- `hermes-memory-tyr`
- `hermes-memory-erotes-wolf`
- `hermes-memory-shared`

Approved role mapping: each profile reads its own wing plus `hermes-memory-shared`; the shared wing is read-only for all profiles; each profile writes only its own wing, and not before the separate write-phase decision (G3).

## 5. Excluded domains

Default-deny: any wing not in the profile allowlist is excluded. In addition, the following are explicitly excluded from read, write, listing and metadata in provider recall:

- Mercator and any vida / vida-vault memory domain.
- Historical transcript wings: `wing_hermes-tyr`, `wing_hermes-erotes-wolf`, `wing_hermes-default`, `wing_hermes-mercator`, `wing_hermes-vida` (and any other `wing_hermes-*`).
- Malformed wing names (the three unusually long or multiline names observed in the 51-wing enumeration; not reproduced here).
- Any other historical wing not explicitly mapped by an owner-approved decision.

Note: the shared Gateway identity can reach wing metadata beyond these; enumeration is a finding, not read access to content. No excluded-domain content was queried in the baseline.

## 6. Source and evidence

Documents read in the ax-mempalace proposal branch `trax/T-MEMPALACE-800/TN-001` (PR #12, open and draft):

- `trax/T-MEMPALACE-800/TN-MEMPALACE-800-001.md` — objective, boundaries, required proof.
- `trax/T-MEMPALACE-800/PRD-MEMPALACE-800.md` §2 (baseline), §5 (non-goals), §12 (OD-01..OD-08 table; all rows status "Needed").
- `trax/T-MEMPALACE-800/SPEC-MEMPALACE-800.md` §1 (proposed status), §4.3 (MP-SCOPE-001..008), §4.4 (MP-RECALL-007), §4.6 (MP-CONFIG-002), §6 (configuration schema), §9 (G0), §10 (required owner decisions).
- `trax/T-MEMPALACE-800/TEK-MEMPALACE-800.md` §5 AD-04 (default-deny scope), AD-05 (caller identity).
- `trax/T-MEMPALACE-800/TNP-MEMPALACE-800.md` (G0 gate, task order).
- `trax/T-MEMPALACE-800/metadata.json` — `status: "proposed"`, `approval: {}`.

Track ledger: `metadata.json` carries no approvals and the PRD/SPEC/TEK are marked proposed; no owner approval of any OD was found in these files.

Collision check (2027-01-01, GitHub code search over `SteynSean11`):

- `T-MEMPALACE-800`: no results in the 32 repositories owned by `SteynSean11`.
- `T-MEMPALACE-700`: present in `ax-mempalace` — adjacent track owning persistent backend and hook transport; not closed, amended or carried here.
- `T-MEM-800`: present in `ax-trax` — separate central-memory contract; needs owner reconciliation, not a duplicate of this track.

Limitation: code search covers default branches only; closed branches and history were not exhaustively searched.

## 7. Owner sign-off

| Field | Value |
|---|---|
| Owner name | Sean Steyn |
| Date | 2027-01-01 |
| Decision (approve / approve with changes / reject) | APPROVE |
| Approved OD-01..OD-08 exceptions or deferrals | None for OD-01..OD-08. T-MEM-800 route distinction confirmed 2027-01-01; reusable semantics noted for design consideration. |
| Signature / confirmation reference | GitHub: SteynSean11 |

Signed by Sean Steyn on 2027-01-01. Recorded by Týr. T-MEM-800 remains a distinct reference track; its server-derived four-field namespace and idempotency/replay rules may inform T-MEMPALACE-800 design without replacing it.
