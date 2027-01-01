# Owner Decision Record 001 — T-MEMPALACE-800 (draft)

**Track:** `T-MEMPALACE-800` (proposed)  
**Date:** 2027-01-01  
**Author:** Týr (draft only; not an owner statement)  
**Status:** DRAFT — owner confirmation required. Unsigned.

> Until the owner sign-off block at the end is completed, this record is a draft. It grants no authority to configure, deploy, publish or implement anything, and it does not ratify the PRD, SPEC or TEK.

## 1. Purpose

Freeze the owner decisions required at G0 for the proposed MemPalace Hermes memory provider (TN-MEMPALACE-800-001). No approval is recorded below except where the owner explicitly confirmed it.

## 2. Settled for drafting (not final ratification)

| Item | Draft position | Basis |
|---|---|---|
| OD-04 owner repository and final track ID/placement | `ax-mempalace`; `T-MEMPALACE-800` at `trax/T-MEMPALACE-800/` | Owner confirmed repository for drafting; collision check (§6); final ratification pending |
| Provider identifier | `apexsigma-mempalace` (working identifier) | Proposal default; still requires owner confirmation (MP-CONFIG-002) |

"Settled for drafting" means the proposal documents and this record may use these names. It is not G0 acceptance and does not authorise implementation.

## 3. Owner decisions OD-01 to OD-08

All rows are PENDING unless stated. "Recommendation" is the proposal's recommendation, not a decision.

| ID | Decision needed | Proposal / recommendation | Status |
|---|---|---|---|
| OD-01 | Which profile is the first provider pilot? | `tyr` — already has a Gateway route and verified known-marker recall | PENDING — owner confirmation required |
| OD-02 | Exact per-profile memory scopes and shared read-only wings | Default-deny allowlists using the four new dedicated wings; Mercator/vida denied; shared wing read-only for all profiles | PENDING — owner confirmation required |
| OD-03 | How caller identity is enforced at the Gateway | Per-profile authenticated Gateway client identity/token with tool and wing allowlists; the shared `hermes-local-pilot` identity is not sufficient | PENDING — owner confirmation required |
| OD-04 | Which owner repository owns the provider package and the final track ID/placement? | `ax-mempalace`; `T-MEMPALACE-800` at `trax/T-MEMPALACE-800/` | SETTLED FOR DRAFTING (repo and ID placement only); final ratification PENDING |
| OD-05 | Is automatic capture allowed after the read-only phase? | Only explicitly approved memory events, never raw turns; write phase is a separate owner decision (G3) | PENDING — owner confirmation required |
| OD-06 | Should the default profile receive a Gateway route before provider rollout? | Yes; prerequisite for default-profile integration, tracked as TN-MEMPALACE-800-002 | PENDING — owner confirmation required |
| OD-07 | Is PostgreSQL/pgvector (or AGE) storage work in scope for this track? | No; storage evaluation stays in a separate storage track | PENDING — owner confirmation required |
| OD-08 | Which external inference providers are approved to receive recalled memory? | Owner-approved destination allowlist; absent approval, recall is disabled for that model (MP-RECALL-007) | PENDING — owner confirmation required |

### 3.1 Document mapping

Proposal commit `15ee8f5` aligns OD-04 to owner repository plus final track ID/placement and OD-08 to approved external inference providers, matching SPEC §10.

### 3.2 Other G0 items outside OD-01..OD-08

| Item | Proposal | Status |
|---|---|---|
| Final provider identifier | `apexsigma-mempalace` | PENDING — owner confirmation required |
| Reconciliation with `T-MEM-800` (ax-trax central-memory Gateway/Omega contract) | Confirm this provider is a distinct route, or reconcile before implementation | PENDING — owner confirmation required |
| Wing names | See §4 | PENDING — owner confirmation required |

## 4. Wing names

Proposed new dedicated wings (owner confirmation required; treat as proposed names, not populated memory, per MP-CONFIG-002):

- `hermes-memory-default`
- `hermes-memory-tyr`
- `hermes-memory-erotes-wolf`
- `hermes-memory-shared`

Proposed role mapping (from TEK AD-04, unconfirmed): each profile reads its own wing plus `hermes-memory-shared`; the shared wing is read-only for all profiles; each profile writes only its own wing, and not before a separate write-phase decision.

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
| Owner name | ______________________ |
| Date | ______________________ |
| Decision (approve / approve with changes / reject) | ______________________ |
| Approved OD-01..OD-08 exceptions or deferrals | ______________________ |
| Signature / confirmation reference | ______________________ |

Until this block is completed by the owner, this record is a draft and grants no authority to configure, deploy or implement.
