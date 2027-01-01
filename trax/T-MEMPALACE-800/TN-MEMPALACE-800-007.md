# TN-MEMPALACE-800-007: Roll out and prove rollback

## 1. Objective

Enable the approved provider on one profile at a time, verify recall and denied controls, monitor failures, and prove a clean rollback that preserves Hub data and native memory.

## 2. Prerequisites

- G3 write pilot is accepted where write mode is used.
- The owner names each profile and the rollout order.

## 3. Implementation Boundaries

- No bulk activation, no automatic configuration changes to unapproved profiles, no deletion of Hub data.
- Do not lift Erotes-Wolf ESTOP or admit Mercator as part of this task.

## 4. Required Proof

- Per-profile status, positive recall, denied-scope control and rollback evidence are recorded.
- Provider disable and a fresh session restore native-only operation; stored data remains intact.

## 5. Dynamic Context Pruning (DCP)

- **Load**: this TN, SPEC rollout/rollback requirements and the current profile list.
- **Keep**: profile state, verification results, rollback evidence and owner approvals.
- **Prune**: implementation history and unrelated profile details.
- **Exit With**: per-profile state, residual risk and track closure readiness.
