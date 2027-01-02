# TN-MEMPALACE-800-001: Freeze the provider contract and owner scope

## 1. Objective

Record the owner decisions needed before any implementation: final track/provider identifiers, memory wing names, per-profile read/write scopes, caller-identity method, approved destination models and capture policy.

## 2. Prerequisites

- Review the Trinity through Trax under SPEC §1.
- This task records scope only. Execution, configuration and production changes require separate authority.

## 3. Implementation Boundaries

- Do not edit live configuration, credentials or services.
- Do not close, amend or carry tasks from T-MEMPALACE-700.
- Do not choose a shared wing or grant any excluded domain access.

## 4. Required Proof

- Dated owner decision record covering OD-01 to OD-08 and the final track/provider identifiers.
- Explicit list of excluded domains and dedicated wing names.

## 5. Dynamic Context Pruning (DCP)

- **Load**: this TN, PRD section 12, SPEC section 10 and the track metadata.
- **Keep**: owner decisions, scope exclusions, identity method and capture policy.
- **Prune**: implementation details, runtime probes and unrelated architecture.
- **Exit With**: decision record, unresolved blockers and the approved next task.
