# TN-MEMPALACE-800-002: Close the default-profile Gateway prerequisite

## 1. Objective

Give the default Hermes profile a verified ApexSigma Gateway MCP route using the existing rotating secret mechanism. Do not activate the memory provider.

## 2. Prerequisites

- Owner approved the default-profile prerequisite under the track contract.
- The target profile and Gateway endpoint are named in the task evidence.

## 3. Implementation Boundaries

- Use the existing supported setup route; do not print, copy or embed credential values.
- Do not change model defaults, other profiles, services or memory provider settings.
- Do not treat a configured entry as proof without a clean-environment test.

## 4. Required Proof

- Clean-environment `hermes -p default mcp test apexsigma-gateway` shows the expected connection and tools.
- Non-secret status readback shows the Gateway entry and no memory provider activation.

## 5. Dynamic Context Pruning (DCP)

- **Load**: this TN, TEK transport sections and current profile configuration names.
- **Keep**: profile target, test result, credential source name and rollback note.
- **Prune**: other profile credentials, unrelated model config and raw test output.
- **Exit With**: evidence path and whether default is ready for provider rollout.
