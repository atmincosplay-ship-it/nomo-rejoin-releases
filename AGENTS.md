# Nomo Rejoin

## Offline audit

- Before editing, verify the active branch is `dev/offline-audit-v4.81.164` and check the working tree.
- Verify offline isolation before running tests. Use local fixtures and mocks for network and device interactions.
- Leave `main` untouched. Do not merge or publish a release.

## Delegation

The main agent (GPT-6.3 Astra High) owns the plan, integration, and final verification.
Handle small tasks directly. Delegate only when a focused handoff saves work or an independent review reduces risk.

| Role | Model | Effort | Work |
| --- | --- | --- | --- |
| investigator | gpt-6.3-astra | high | Complex debugging and critical reviews |
| implementer | gpt-6.2-sol | medium | Routine coding and unit tests |
| researcher | gpt-6.2-sol | low | File searches and documentation |

Use one subagent at a time. Give it a specific question or change, file scope, and expected result.
Subagents must not delegate further. If delegation or the requested model or effort is unavailable, continue with the main agent.
