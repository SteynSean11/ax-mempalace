# TN-MEMPALACE-800-003 · implementation evidence, not closure

## Baseline before the correction

Local read-back, 2027-01-01 SAST. Original candidate `SteynSean11/ax-mempalace` at `05f2185dea2f6c4df291d8fcb5af63f213612dd8` (provider code `b3d3905` plus README `05f2185`); comparison parent `54ef2e2c8c0d91232041bcdb909ca31a6ec7013d`. Local and remote TN-003 heads matched. Only `hermes_plugin/` differs from that parent. The original evidence-only handoff preceded the correction below. Neither changes task status.

### TN §4 proof at 05f2185

From repository root, using installed Hermes `d8778557d325ba4ad5c7da02ec9717c7e7b72e66` (host-dependent):

- `git diff --check 54ef2e2..05f2185` — exit 0.
- `python3 -m unittest discover -s hermes_plugin/apexsigma-mempalace/tests` — exit 0, 58 passed. `test_gateway_envelope.py` and `test_provider.py` cover successful responses, failed/malformed envelopes, auth, timeout, mismatched rows, budget and cache isolation; `test_scope_policy.py` covers settings and scope checks. Fixture transport only.
- `python3 -B -m unittest discover -s hermes_plugin/apexsigma-mempalace/tests -p 'test_write_receipts.py' -v` — exit 0, 8 passed (subset). AT-07: no exposed tool schemas, no lifecycle writes, only `serve` search during the fixture lifecycle; direct tool requests refused.
- `hermes plugins validate hermes_plugin/apexsigma-mempalace` — exit 0. Advisory for private `ConfigStore`/`ConfigLayer` and MCP interpolation imports; recheck on Hermes upgrades.
- `hermes_plugin/README.md` records an earlier empty-result transport dry run. Not repeated; it does not establish marker retrieval, isolation or pilot approval.

### Finding at 05f2185

`MP-RECALL-007` / OD-08: `schemas.py:model_allowed` accepts model-name suffixes without proving the actual inference destination. `allowed_models` can expand rather than narrow the approved set. Reproduced locally without a network call from `hermes_plugin/apexsigma-mempalace/tests`:

```bash
python3 -B -c 'from _support import schemas; print([schemas.model_allowed(m,p) for m,p in [("",()),("proxy/gpt-4o",()),("other/claude-3",()),("deepseek-chat",("*",)),("deepseek-chat",())]])'
```

Observed `[False, True, True, True, False]`. The middle three are not proof of an approved OpenAI or Anthropic route. Keep recall off until destination identity is enforced and tested; Gateway wing controls cannot decide where Hermes sends retrieved text. This is the pre-fix result.

## MP-RECALL-007 correction · 2027-01-01 SAST

Owner instruction: “Please correct the TN-003 issue and prepare it for commit and PR. Then commit all changes and Create PRs”. Publication only, not deployment or ratification.

Hermes `agent/turn_context.py:_memory_turn_start_and_prefetch` passes a model name before the route is known. `agent/turn_api_request.py` passes resolved provider and base URL to `llm_request` on each attempt. The provider now returns empty prefetch text. It decorates only a matching request copy after checking the route. An unresolved route or unsupported message shape leaves the request untouched. Model patterns cannot grant another destination.

### Reproduction from repository root (host-dependent)

With the installed Hermes Python on PATH and TMPDIR set to a writable scratch directory, use the commands in `hermes_plugin/README.md`. On this host the imported memory provider, turn context, API request and middleware modules were byte-identical to the Hermes reference revision above.

- Before changing the implementation, `python3 -B -m unittest discover -s hermes_plugin/apexsigma-mempalace/tests -k never_publishes` failed four subcases: raw recall was replayable. The same test passed after the change. The standalone policy probe above now returns `[False, False, False, False, False]` because it has no route information.
- `python3 -B -m unittest discover -s hermes_plugin/apexsigma-mempalace/tests` — 63 passed, including AT-07, fake proxy, wildcard widening, missing/mismatched metadata, warm-cache fallback, session switch and in-flight turn change.
- `hermes_plugin/tests/route_smoke.py` — both `host` and `in_process` passed. Real loader, memory manager and middleware dispatcher, disposable home, loopback fixture Gateway, synthetic model request metadata. For each mode two direct attempts received the fixture marker, four denied attempts did not, two search calls, no original request mutation. No live LLM or production Gateway traffic.
- `hermes plugins validate hermes_plugin/apexsigma-mempalace` passed with a private-import advisory (now also the memory fencing helper). Ruff 0.4.10 lint and format checks passed for `hermes_plugin/`.

These tests cover the plugin boundary, not later transport changes, other plugins or previous history. Direct endpoint checks do not inspect network resolution or vendor-side routing. Prove deployed route and wing controls before activation. A native prefetch status notification is not evidence of a request-time hit; the provider does not claim direct UI announcement of a request-time hit.

Attach the correction and evidence to the existing TN-003 branch and a draft PR. This preserves the original baseline finding as history and does not tick any ledger, approve a track or authorise deployment.

## Governance at the initial read-back

Remote `beta` at `6896b6bf69397de163993f0b04d38a8c406ac44a` contains neither this track nor the provider. PR #12 is the draft proposal (`15ee8f52cb0c94080b484ea9b6d164cc45b03074`), not the TN-003 implementation. No TN-003 PR or merged evidence existed at that baseline. The candidate ledger is `proposed`, `approval: {}`; TN-001 has a decision record but remains unchecked. Require admission, predecessor closure, reviewed implementation merge and verification against the landed revision before a closure update. No test here authorises installation, activation or live writes.
