# TN-MEMPALACE-800-004 — dedicated Gateway identity: partial observations

2027-01-02 (SAST) · HOST-DEPENDENT · not a task closure, policy grant or rollback receipt.

The agent switched the user service to the source for [ax-gateway #111](https://github.com/SteynSean11/ax-gateway/pull/111) (`061879861741bcdb6f4e61a4a1c1568627a5022f`) using a user-systemd override. The original deployment and client backup were retained at the time. The agent added `hermes_memory_tyr` and ran the Gateway rotation CLI. These were agent operations, **not** owner-applied changes. This note does not certify that the running process or its dependencies still match that revision.

## Read and denial controls

The intended grants were `native_tool:serve` and `apexsigma-mempalace-hub.mempalace_search`. The direct probe used the dedicated identity rather than a caller-provided profile label. The [readback](TN-MEMPALACE-800-005-G2-LIVE-EVIDENCE.json) records successful marker searches in `hermes-memory-tyr` and `hermes-memory-shared` and an unsuccessful search in `hermes-memory-default` with no marker. The [denial responses](TN-MEMPALACE-800-005-G2-DENIAL-EVIDENCE.json) show `Access denied` for `list_mcp_servers` and for `serve` dispatching `mempalace_add_drawer`. Tool discovery is not permission to execute a tool. The rejected request is not a separate audit of stored data.

## Limits and outstanding work

`apexsigma-gateway-memory` was selected in provider settings. A broader explicit Gateway entry remained on the profile. The direct credential controls do not independently trace the provider's effective identity, eliminate all fallback paths or prove whole-profile isolation. The same captures are used in TN-005, not a second independent run.

TN-004.4 is open. Owner-applied policy rollback, old-credential rejection, recheck after rotation, and confirmation that only approved access is restored remain outstanding. Disable the provider before any policy rollback. Do not restore a stale token backup, expose credentials or fall back to a shared bearer. No live action is requested by this record.
