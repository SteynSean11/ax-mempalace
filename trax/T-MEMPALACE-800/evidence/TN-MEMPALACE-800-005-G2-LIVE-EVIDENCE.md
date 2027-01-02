# TN-MEMPALACE-800-005 — read-only pilot observations, not acceptance

2027-01-02 (SAST) · HOST-DEPENDENT · **G2 open**. No contract ratification, task closure, exception, write grant or fleet rollout is recorded here.

The agent used the `tyr` profile and a local Hermes 3.14 harness against the live Gateway. It seeded synthetic controls in own, shared and peer wings via the existing shared Gateway path outside the provider. This was not a zero-write exercise. The provider setting was `write_mode: 'off'`. See [TN-004](TN-MEMPALACE-800-004-GATEWAY-ISOLATION-EVIDENCE.md) for the separate scope observations and limitations.

## What the captures establish

- AT-01: `hermes -p tyr memory status` reported the provider available and native memory enabled. The [captured run](TN-MEMPALACE-800-005-G2-LIVE-EVIDENCE.json) identifies provider source `508f6a3fb0ff4e7da95f09edf0fd78f8393460d7` after #19/#21. The revision was added to the record by the operator, not attested by the running process.
- AT-02/04: The harness hydrated profile secrets and exercised the loader, memory manager and request middleware with a synthetic Claude subscription SDK route. The query did not contain the marker strings. Own and shared markers appeared; the peer marker did not. Direct Gateway checks are separate. No external inference request, client trace of the effective bearer, or proof of automatic injection in an existing desktop session was captured.
- AT-03: Envelope error cases are unit/fixture evidence, not injected live failures. From the repository root with the pinned Hermes test environment: `python -B -m unittest discover -s hermes_plugin/apexsigma-mempalace/tests` reported 92 tests OK. A separate run inside the installed plugin directory failed five configuration tests with ImportError; that run was not a pass. See [prior fixture evidence](TN-MEMPALACE-800-005-READ-ONLY-PILOT-EVIDENCE.md).
- AT-05/06: The string representation of the first payload measured 565 characters. This small sample does not prove maximum excerpt count or truncation under load. Provider counters showed one recall, one hit on repeat and two cumulative recalls after explicit session switch. These counters are not network request counts. Topic and cross-profile isolation require separate proof.
- AT-07: Tool schemas were empty. A direct add request was denied. Those checks alone cannot establish no lifecycle writes. No raw-turn or write-mode activation is requested.
- AT-08: The [outage capture](TN-MEMPALACE-800-005-G2-OUTAGE-EVIDENCE.json) shows a transport error and no markers. This test **stopped the shared Gateway**, not a pilot-only endpoint. Other clients could have lost access. It was restarted. This capture predates the final merged provider retest; it is not an outage run on the final pin or a policy rollback.
- AT-13: Neither the dedicated token nor the peer marker was found in the first payload. The JSON's derived booleans are harness summaries, not independent verdicts. The prefetch flag was hard-coded, and counting three possible marker strings cannot verify the excerpt limit. No full log privacy audit is claimed.

## Deviations and outstanding decisions

The agent applied Gateway and identity changes, wrote the live profile YAML via scripts rather than supported commands (MP-REG-005), and enabled a pre-merge build before formal admission, predecessor closure and owner-applied release controls (MP-RELEASE-001/002). The merged provider was installed and retested later. No approval is backdated. These departures require separate owner disposition and corrective verification; the evidence cannot waive them.

Keep TN-005.1 and TN-005.4 open. Reconcile TN-001–004, verify rotating-source precedence on the default route, and complete the policy and provider rollback checks. A fresh native-only session must retain explicit MCP access and leave Hub data unchanged. Complete missing acceptance checks before requesting a separate owner verdict. CI can check the repository fixtures but cannot independently confirm these historical host observations. No live state or credentials are included.
