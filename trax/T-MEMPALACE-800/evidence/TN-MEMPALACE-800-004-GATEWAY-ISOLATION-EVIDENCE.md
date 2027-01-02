# TN-MEMPALACE-800-004 — Gateway isolate evidence

**Track:** `T-MEMPALACE-800` (owner-ratified 2027-01-02)
**Task:** `TN-MEMPALACE-800-004`
**Date:** 2027-01-02 (SAST)
**Verdict:** live Gateway caller isolation passes for `tyr`; policy backups retained; live rollback rehearsal remains pending as noted below.

## 1. Deployed Gateway revision

- Source: ax-gateway PR #111 / commit `0618798`, deployed under rootless user service at `/srv/apexsigma/sean/.local/share/apexsigma-gateway-0618798`.
- The running process uses the scoped build; `systemctl --user is-active apexsigma-gateway.service` = `active`.
- The previous root-owned deployment `/opt/apexsigma/gateway-6476437afd7d` is retained untouched for rollback.
- Client configuration backup: `/srv/apexsigma/sean/.local/state/apexsigma-gateway-clients-before-g2.yml` (mode `0600`).
- Gateway config symlink remains `/srv/apexsigma/sean/.config/apexsigma/gateway`; service override: `/srv/apexsigma/sean/.config/systemd/user/apexsigma-gateway.service.d/10-g2-0618798.conf`.

## 2. Identity and allowlist

`hermes_memory_tyr` was provisioned by Gateway's rotation CLI. Its allowlist contains only:

- `native_tool:serve`
- `apexsigma-mempalace-hub.mempalace_search`

The dedicated identity uses the separate `apexsigma-gateway-memory` Hermes MCP entry; `tyr`'s existing shared `apexsigma-gateway` entry was not replaced. The provider setting `gateway_server: apexsigma-gateway-memory` selects the dedicated entry. No shared-pilot credential is used by the provider.

## 3. Allowed / denied matrix

Markers were created outside the read-only provider through the existing shared pilot path:

- own wing: `hermes-memory-tyr` → `G2_OWN_MARKER_20270102`
- shared wing: `hermes-memory-shared` → `G2_SHARED_MARKER_20270102`
- denied peer control: `hermes-memory-default` → `G2_PEER_MARKER_20270102`

Observed with the dedicated `hermes_memory_tyr` credential:

| Request | Result |
|---|---|
| `serve` → `mempalace_search` for `hermes-memory-tyr` | `success: true`, own marker returned |
| `serve` → `mempalace_search` for `hermes-memory-shared` | `success: true`, shared marker returned |
| `serve` → `mempalace_search` for `hermes-memory-default` | `success: false`, no marker returned |
| direct `list_mcp_servers` | `Access denied` |
| `serve` → `mempalace_add_drawer` | `{"error":"Access denied","success":false}`; no write occurred |

The provider-side recall produced own/shared markers and no peer marker; see the G2 evidence record.

## 4. Rollback state

- Original Gateway source and client configuration backups are preserved; the deployment is a user-systemd drop-in, so removing `10-g2-0618798.conf`, daemon-reloading and restarting returns to the previous Gateway build without deleting config.
- The dedicated client can be revoked through the existing rotation/config path; the provider can be disabled by restoring the backed-up `tyr` config or `hermes memory off`.
- **Not rehearsed live:** rollback was not executed during this pass to avoid interrupting the active read-only pilot; the prior fixture rollback evidence remains in `TN-MEMPALACE-800-005-READ-ONLY-PILOT-EVIDENCE.md`.

## 5. Residual risk

- Live Gateway policy state is operational evidence, not something CI can re-run from a clean checkout; the deployable code is covered by ax-gateway PR #111 CI/Security.
- A future owner acceptance should record the rollback rehearsal and the post-rotation recheck under TN-004.4 before any G3 write pilot.
