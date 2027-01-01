# TN-MEMPALACE-800-006 — approved-event write-path evidence

**Track:** `T-MEMPALACE-800` (proposed)
**Task:** `TN-MEMPALACE-800-006`
**Date:** 2027-01-02 (SAST)
**Branch:** `trax/T-MEMPALACE-800/TN-006` (stacked on TN-005 `adf30d3`)
**Verdict:** fixture-level AT-09..AT-11 pass; live G3 activation is blocked.

## 1. Scope

Implemented in the isolated worktree only. `write_mode` defaults to `off`; no
live profile, Gateway policy, credential, Hub record or service was changed.
No raw-turn capture, diary write, compression checkpoint or direct storage
access was added.

## 2. Verification

```text
python3 -B -m unittest discover -s hermes_plugin/apexsigma-mempalace/tests
78 tests OK (was 63)
```

Covered: AT-07 read-only default, per-item add/readback receipts with failed
items, wrong-wing readback rejection, credential-like content rejection,
cross-scope and within-scope duplicate controls, stable `event_id` idempotency
and conflict detection, timeout-before/after-commit reconciliation, bounded
queue saturation, and delete/supersede/correction scope refusal.

## 3. Duplicate-scope finding

Installed Hub `tool_checkpoint` calls global `tool_check_duplicate(content)`
without a wing/room filter (`mcp_server.py:3476`, `:1739`), so it can suppress a
legitimate item in another scope. The implementation does **not** use
`mempalace_checkpoint` or diary writes. It uses one explicit
`mempalace_add_drawer` per event; its deterministic id derives from
`wing|room|content`, so identical content in different wings gets distinct ids,
while the same wing/room/content is idempotent.

## 4. Gaps before live G3

- No live Gateway/Hub AT-09..AT-11 evidence; fixture proof only.
- Gateway caller policy must separately allow `mempalace_add_drawer`,
  `mempalace_get_drawer` and `mempalace_delete_drawer` for the approved profile;
  PR #111 currently grants only search.
- Receipts and pending queue are process-memory only. Supersede/delete of a prior
  event must be in the same process; timeout delete reconciliation is basic.
- Owner approval of the write capture policy and scope remains required; the
  read-only provider is unchanged by default.
