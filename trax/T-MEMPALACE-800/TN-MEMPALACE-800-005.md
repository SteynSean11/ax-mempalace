# TN-MEMPALACE-800-005: Prove the read-only pilot

## 1. Objective

Run the read-only provider against the approved profile and prove scoped recall, failure behavior, privacy controls and rollback with no persistence.

## 2. Prerequisites

- G0 decisions are recorded.
- TN-MEMPALACE-800-002, 003 and 004 are complete.
- Owner approved the pilot profile and data scope.

## 3. Implementation Boundaries

- No write mode; no provider mutation tools.
- Use synthetic or approved scoped markers only; no excluded-wing content retrieval.
- Do not claim hard isolation beyond what the Gateway enforces.

## 4. Required Proof

- Acceptance tests AT-01 to AT-08 and AT-13 pass.
- Known-marker recall returns the expected record and wrong-wing control returns none.
- Disabling the provider restores native memory and explicit MCP tools.

## 5. Dynamic Context Pruning (DCP)

- **Load**: this TN, SPEC section 9, approved scope and test fixtures.
- **Keep**: pass/fail results, failures, denied controls and rollback evidence.
- **Prune**: implementation details outside the tested scope.
- **Exit With**: pilot verdict and the gate decision for persistence.
