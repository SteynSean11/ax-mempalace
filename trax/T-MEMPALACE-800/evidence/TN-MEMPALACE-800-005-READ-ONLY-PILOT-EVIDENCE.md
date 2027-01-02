# TN-MEMPALACE-800-005 — read-only pilot acceptance evidence

**Track:** `T-MEMPALACE-800` (proposed)
**Task:** `TN-MEMPALACE-800-005`
**Date:** 2027-01-01 (SAST)
**Branch:** `trax/T-MEMPALACE-800/TN-005` (stacked on TN-003 head `4975011c861bdfce323a3665405f545a2527d119`)
**Verdict:** fixture-level read-only acceptance passes; live G2 evidence remains open.

## 1. Scope and boundary

Owner instruction: “Please proceed with TN-005”. This run used a disposable `HERMES_HOME`, the real Hermes plugin loader/memory manager/middleware dispatcher, and a loopback MCP fixture Gateway. No live profile, credential, service, Hub record or inference endpoint was changed or called. Markers are synthetic. The real `tyr` profile remains unactivated; Gateway scope policy (ax-gateway PR #111) is not merged or deployed, and the approved wings are not populated. This is fixture-level evidence for the TN-005 acceptance methods, not a claim that G2 is accepted.

## 2. Acceptance results

| Test | Result | Evidence |
|---|---|---|
| AT-01 config discovery | PASS (disposable profile) | `hermes memory status` with disposable `HERMES_HOME` reports `Provider: apexsigma-mempalace`, `Plugin: installed ✓`, `Status: available ✓`, and built-in memory enabled. |
| AT-02 transport | PASS (fixture + prior dry run) | `hermes_plugin/tests/route_smoke.py` and `tn005_pilot.py` exercise only `serve` → `mempalace_search`; fixture call logs contain only owned/shared wings. Prior live Gateway dry-run returned empty rows without a direct Hub/CLI/DB path. |
| AT-03 envelope | PASS | 63 unit tests pass, including success, error, malformed, 401/403, timeout, server mismatch and no-secret-output cases in `test_gateway_envelope.py`. |
| AT-04 scope | PASS | `tn005_pilot.py` (both `in_process` and `host`) returns `TN005-OWN-MARKER` from `hermes-memory-tyr` and `TN005-SHARED-MARKER` from `hermes-memory-shared`; `TN005-DENIED-MARKER` is discarded and never appears. Calls were exactly `[own, shared]`. |
| AT-05 budget | PASS | `test_provider.py` budget tests enforce ≤3 excerpts and ≤1500 characters and deterministic truncation. |
| AT-06 cache | PASS | Repeat same-session query reused cache (no extra Gateway calls); `on_session_switch` caused fresh own/shared calls (2 additional). Unit cache isolation tests pass. |
| AT-07 read-only | PASS | Provider exposes no tools (`get_all_tool_names() == set()`, `get_tool_schemas() == []`); lifecycle write hooks are no-ops; 8 write-free proof tests pass. |
| AT-08 outage | PASS | After the fixture Gateway was stopped, the next request returned no memory context and provider counted a transport error; Hermes did not raise. |
| AT-13 privacy | PASS | Denied marker and secret sentinel absent from returned context; failure-log privacy test passes. No secret value was present in fixtures or output. |
| Disable / rollback | PASS (disposable profile) | `hermes memory off` changed the disposable config; `hermes memory status` reported `Provider: (none — built-in only)` with built-in memory still enabled; `mcp_servers.apexsigma-gateway` remained present. |

## 3. Commands and results

```text
python3 -B -m unittest discover -s hermes_plugin/apexsigma-mempalace/tests
63 tests OK

env -i PATH="$PATH" TMPDIR="$TMPDIR" "$(command -v python3)" -B hermes_plugin/tests/tn005_pilot.py in_process
AT-01/04/06/07/08/13/rollback pass; calls [own, shared, own, shared]

env -i PATH="$PATH" TMPDIR="$TMPDIR" "$(command -v python3)" -B hermes_plugin/tests/tn005_pilot.py host
same fixture acceptance result
```

The fixture checks that the provider only sends exact `serve` calls for approved wings and that denied rows are filtered. The live Gateway route still requires the approved profile activation and dedicated Gateway identity policy from TN-004/PR #111 before real known-marker and isolation evidence can be recorded.

## 4. Gate and next action

- **G2 — read-only pilot:** fixture acceptance evidence is present; **not accepted for G2** because it was not run on the activated `tyr` profile with live Gateway enforcement and populated approved markers.
- **TN-005:** remains open until live evidence and owner acceptance; no persistence or G3 work started.
- **No writes:** no provider mutation, diary/checkpoint write, Hub record or credential was created, changed or deleted.
