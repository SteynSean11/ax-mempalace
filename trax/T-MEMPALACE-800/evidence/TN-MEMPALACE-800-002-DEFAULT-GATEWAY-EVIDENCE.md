# TN-MEMPALACE-800-002 Evidence — Default-Profile Gateway Prerequisite

**Track:** `T-MEMPALACE-800` (proposed)  
**Task:** `TN-MEMPALACE-800-002`  
**Date:** 2027-01-01 (SAST)  
**Status:** Complete — clean-environment proof recorded

## 1. Authorization and boundary

- Owner instruction: proceed with `TN-MEMPALACE-800-002` (2027-01-01).
- Scope: default Hermes profile only; add the ApexSigma Gateway MCP route using the existing rotating secret command.
- No memory provider activation; no model changes; no credential values copied, printed or embedded; no other profile or service changed.
- At the time of this prerequisite test, the TN-001 decision record was an unsigned draft. The [signed OD-01–OD-08 record](OWNER-DECISION-RECORD-001.md) now accompanies this evidence. This route test is not contract ratification, provider activation or G2 acceptance.

## 2. Pre-change state

- Default profile: `/srv/apexsigma/sean/.hermes/config.yaml`
- `hermes -p default mcp list --json` → `[]`
- `hermes -p default memory status` → `Provider: (none — built-in only)`
- Default `.env` already contained the existing `APEXSIGMA_GATEWAY_HERMES_TOKEN` key name; no value was read into evidence.
- Rotating secret source already present at `/srv/apexsigma/sean/.local/state/apexsigma-gateway-local-pilot/hermes.env` (0600, `ax-sean`); it contains the `APEXSIGMA_GATEWAY_HERMES_TOKEN` key.

## 3. Changes applied

Default config only, via supported `hermes -p default config set`:

- `mcp_servers.apexsigma-gateway.url = http://127.0.0.1:8787/mcp`
- `mcp_servers.apexsigma-gateway.headers.Authorization = Bearer ${APEXSIGMA_GATEWAY_HERMES_TOKEN}`
- `secrets.command.enabled = true`
- `secrets.command.command = cat /srv/apexsigma/sean/.local/state/apexsigma-gateway-local-pilot/hermes.env`

Backup before change:

- `/srv/apexsigma/sean/.hermes/backups/T-MEMPALACE-800-002-default-config.yaml`
- SHA-256: `3e2614f43f9161adae332ea3340e3bcb5883ae7c98f4df104333f1247c7b9a62`

Config diff contains only the Gateway MCP entry and the `secrets.command` block; no other default-profile settings changed.

## 4. Verification

### Non-secret status readback

`hermes -p default mcp list --json`:

```json
[
  {
    "name": "apexsigma-gateway",
    "transport": "http",
    "target": "http://127.0.0.1:8787/mcp",
    "enabled": true
  }
]
```

`hermes -p default memory status`:

```text
Built-in (MEMORY.md / USER.md):
  Memory injection:   enabled
  User profile:       enabled
  Memory tool:        enabled
Provider:  (none — built-in only)
```

### Clean-environment connection test

Command shape (run with `env -i`, no inherited `APEXSIGMA_GATEWAY_HERMES_TOKEN`):

```text
env -i HOME=/srv/apexsigma/sean PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 TERM=dumb \
  /srv/apexsigma/sean/.local/bin/hermes -p default mcp test apexsigma-gateway
```

Result:

- `Transport: HTTP → http://127.0.0.1:8787/mcp`
- `✓ Connected (729ms)`
- `✓ Tools discovered: 8`
- The secret was resolved through the configured rotating command helper, not an inherited environment variable.
- Authorization value was displayed only as `***`.

## 5. Result

Default profile is ready for the read-only provider pilot work from the Gateway-route perspective. The memory provider remains inactive; no provider configuration was added.

Rollback: restore `/srv/apexsigma/sean/.hermes/backups/T-MEMPALACE-800-002-default-config.yaml` over `/srv/apexsigma/sean/.hermes/config.yaml` and run the clean-environment `mcp list` check again. No credential or service rollback is required.
