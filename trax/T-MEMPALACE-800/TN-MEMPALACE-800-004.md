# TN-MEMPALACE-800-004: Enforce profile scope at the Gateway

## 1. Objective

Give approved profiles authenticated Gateway identities with explicit tool and wing allowlists, and prove the allowed and denied cases without relying on a config profile label.

## 2. Prerequisites

- G0 owner decision selects the identity mechanism.
- Gateway configuration changes are owner-applied and reversible.

## 3. Implementation Boundaries

- Do not use the shared hermes-local-pilot token as proof of per-profile isolation.
- Do not expose excluded wings or mutation tools to a profile that should not have them.
- Do not rotate or print credentials outside the approved mechanism.

## 4. Required Proof

- Evidence shows an allowed read for one profile and a denied read/tool for another.
- Provider configuration cannot override the Gateway-enforced scope.
- Rollback restores the previous Gateway policy.

## 5. Dynamic Context Pruning (DCP)

- **Load**: this TN, TEK AD-05 and SPEC scope/security sections.
- **Keep**: identity mapping, allow/deny matrix, evidence and rollback.
- **Prune**: provider internals and storage work.
- **Exit With**: identity assignment, allowed/denied matrix and residual risk.
