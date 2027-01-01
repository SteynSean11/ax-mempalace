# TN-MEMPALACE-800-006: Implement verified persistence

## 1. Objective

After separate owner approval, implement approved selective persistence with per-item receipts, readback, scoped idempotency, retry reconciliation, bounded queue backpressure and deletion/supersession semantics.

## 2. Prerequisites

- G2 read-only pilot is accepted.
- Owner separately approved the write scope and capture policy.
- The duplicate query has been shown to be wing/room-scoped or a scope-safe alternative is approved.

## 3. Implementation Boundaries

- No raw turn capture by default.
- Keep compression.checkpoint_required off and do not claim pre-compression durability.
- No storage migration, direct database or second writer.
- A failed or unknown write must not be reported as stored.

## 4. Required Proof

- AT-09 to AT-11 pass, including a deliberately failed item, cross-scope duplicate control, timeout after guessed commit and queue saturation.
- Readback verifies approved stored items under the intended scope.

## 5. Dynamic Context Pruning (DCP)

- **Load**: this TN, TEK section 7 and SPEC persistence requirements.
- **Keep**: per-item receipt examples, failure classes, scope controls and rollback.
- **Prune**: read-only recall internals and raw memory content.
- **Exit With**: write-mode evidence, residual risks and rollout recommendation.
