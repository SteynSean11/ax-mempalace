# TN-MEMPALACE-800-003: Implement the read-only provider

## 1. Objective

Implement the standalone apexsigma-mempalace Hermes provider with Gateway `serve` transport, response-envelope validation, default-deny allowlisted recall, context budgets and no write tools.

## 2. Prerequisites

- G0 decisions are recorded.
- The installed Hermes MemoryProvider contract and MemPalace Hub tools are pinned for the implementation revision.

## 3. Implementation Boundaries

- No direct Hub, local Chroma, PostgreSQL/AGE, CLI or new daemon.
- No write hooks, write tools, diary writes or checkpoint writes in read-only mode.
- Do not import or copy on-disk palace data.

## 4. Required Proof

- Unit and contract tests cover success, error, malformed envelope, 401, timeout, wrong-wing discard, context budget and cache isolation.
- `AT-07` proves no write tool or lifecycle write exists.

## 5. Dynamic Context Pruning (DCP)

- **Load**: this TN, TEK sections 5-6 and SPEC sections 4-6.
- **Keep**: transport contract, scope rules, budgets and test evidence.
- **Prune**: write implementation, storage design and unrelated plugins.
- **Exit With**: changed files, test results and known gaps.
