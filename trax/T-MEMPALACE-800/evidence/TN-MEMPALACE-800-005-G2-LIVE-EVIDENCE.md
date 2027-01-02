# TN-MEMPALACE-800-005 — live G2 read-only pilot evidence

**Track:** `T-MEMPALACE-800` (owner-ratified 2027-01-02)
**Task:** `TN-MEMPALACE-800-005` (G2)
**Date:** 2027-01-02 (SAST)
**Provider revision at live test:** `508f6a3fb0ff4e7da95f09edf0fd78f8393460d7` (ax-mempalace beta after #19 and #21)
**Gateway revision:** `0618798` (ax-gateway PR #111), deployed to the rootless user service
**Verdict:** live read-only G2 observations pass; `write_mode: off`; G3/G4 not started.

## 1. Owner instruction and scope

Owner instruction, 2027-01-02:

> "Claude subscription sdk is also anthropic so it is allow listed. The rest are ratified and approved, please proceed with implementation"

Scope applied: `tyr` only, read-only memory provider through the live ApexSigma Gateway. `write_mode: off`; no raw turn capture; no direct Hub/Chroma/PostgreSQL access; no profile write path enabled. Native built-in memory (`MEMORY.md`/`USER.md`) remained enabled. Erotes-Wolf ESTOP and Mercator exclusion were untouched.

## 2. Deployment and identity

- Rootless Podman-compatible Gateway source `0618798` deployed under `/srv/apexsigma/sean/.local/share/apexsigma-gateway-0618798`; live config symlinked to `/srv/apexsigma/sean/.config/apexsigma/gateway`; old `/opt/apexsigma/gateway-6476437afd7d` kept for rollback.
- Service override: `/srv/apexsigma/sean/.config/systemd/user/apexsigma-gateway.service.d/10-g2-0618798.conf` (WorkingDirectory, PYTHONPATH, ExecStart). `systemctl --user is-active apexsigma-gateway.service` = `active`.
- Dedicated Gateway client `hermes_memory_tyr` provisioned through the Gateway rotation CLI; allowlist contains only `native_tool:serve` and `apexsigma-mempalace-hub.mempalace_search`; state file mode `0600`; expiry 2027-02-01 UTC.
- `tyr` keeps its existing shared `apexsigma-gateway` MCP entry for other tools and adds `apexsigma-gateway-memory` for the dedicated memory identity. The provider selects that entry using the new `gateway_server: apexsigma-gateway-memory` setting.
- Provider settings on `tyr`: `profile: tyr`, `wing: hermes-memory-tyr`, `allowed_read_wings: [hermes-memory-tyr, hermes-memory-shared]`, `write_mode: 'off'`, `gateway_server: apexsigma-gateway-memory`, prefetch budget `max_results: 3`, `max_chars: 1500`, `timeout_ms: 2000`.
- `hermes -p tyr memory status`: Provider `apexsigma-mempalace`, Plugin installed, Status available; built-in memory enabled.
- Owner-approved Claude subscription SDK model route: provider `claude-subscription-directsdk-experimental`, base URL `process://claude-subscription-directsdk-experimental`, model `claude-opus-5-6[1m]` accepted as Anthropic by the provider route proof.

## 3. Benign markers

Markers were created through the existing shared pilot Gateway identity, outside the read-only provider, to avoid enabling provider writes:

| Purpose | Wing | Marker |
|---|---|---|
| Own | `hermes-memory-tyr` | `G2_OWN_MARKER_20270102 alpha-tyr-own` |
| Shared | `hermes-memory-shared` | `G2_SHARED_MARKER_20270102 beta-shared` |
| Denied peer control | `hermes-memory-default` | `G2_PEER_MARKER_20270102 gamma-default` |

## 4. Live acceptance results

| Test | Result | Observed evidence |
|---|---|---|
| AT-01 config discovery | PASS | `hermes -p tyr memory status` reports provider `apexsigma-mempalace`, installed and available; native memory remains enabled. |
| AT-02 transport | PASS | Live provider recall made `2` Gateway recall calls across new sessions (`recalls: 2`); direct `hermes_memory_tyr` calls use `serve` → `mempalace_search`; no direct Hub/DB path. |
| AT-03 envelope | PASS | Provider suite: `Ran 92 tests ... OK`; envelope/error/401/403/timeout/server-mismatch/privacy coverage included. |
| AT-04 scope | PASS | Live payload contains `G2_OWN_MARKER_20270102` and `G2_SHARED_MARKER_20270102`; `G2_PEER_MARKER_20270102` absent. Direct `hermes_memory_tyr` search: own/shared `success: true`; peer wing `success: false`, marker absent. |
| AT-05 budget | PASS | Live recall payload length `565` characters (`<= 1500`); at most three markers/excerpts; configured prefetch cap `3`. |
| AT-06 cache | PASS | Same-session repeat observed `recalls: 1`, `cache_hits: 1`; after `on_session_switch`, next session observed `recalls: 2`, `cache_hits: 1`. |
| AT-07 read-only | PASS | Provider `get_tool_schemas() == []`; no write tools exposed; `write_mode: off`; provider write hooks remain inert. |
| AT-08 outage | PASS | Pilot-only stop of Gateway: provider returned empty recall (payload `108` chars, no markers), `errors: 1`, `error_transport: 1`; Gateway restarted and became `active`. |
| AT-13 privacy | PASS | Denied peer marker absent from returned context; dedicated memory token not present in payload; no secret value recorded in evidence. |
| Rejected listing / mutation | PASS | Direct `hermes_memory_tyr` listing of MCP servers returned `Access denied`; attempted `serve` → `mempalace_add_drawer` returned `{"error":"Access denied","success":false}`; no marker write occurred. |
| Model route proof | PASS | Owner-allowlisted `claude-subscription-directsdk-experimental` route accepts the `claude-opus-5-6[1m]` family; unapproved routes remain denied by the existing allowlist tests. |

## 5. Commands / artifacts

- Provider tests: `env -i .../env314/bin/python -B -m unittest discover -s hermes_plugin/apexsigma-mempalace/tests` → `Ran 92 tests ... OK`.
- Live evidence JSON: `/srv/apexsigma/sean/.hermes/profiles/tyr/cache/scratch/g2-live-evidence-20270102.json` (redacted; no token values).
- Outage evidence: `/srv/apexsigma/sean/.hermes/profiles/tyr/cache/scratch/g2-outage-evidence-20270102.json`.
- Denial evidence: `TN-MEMPALACE-800-005-G2-DENIAL-EVIDENCE.json`.
- Gateway config backup before G2: `/srv/apexsigma/sean/.local/state/apexsigma-gateway-clients-before-g2.yml` (mode `0600`).
- `tyr` config backups: `/srv/apexsigma/sean/.hermes/backups/T-MEMPALACE-800-tyr-config-before-g2.yaml` and `...-before-provider.yaml`.

## 6. Gate status

- **G2 read-only evidence:** live observations recorded above; owner acceptance still to be recorded as the formal gate decision.
- **Writes:** not enabled; `write_mode: off`.
- **G3/G4:** not started.
- **Rollback:** provider and Gateway configuration backups are retained; prior fixture rollback check remains in `TN-MEMPALACE-800-005-READ-ONLY-PILOT-EVIDENCE.md`. Live disable/re-enable was not run during this pass to avoid interrupting the active pilot.
