# Conditional writes

A request to perform a write only after a condition is satisfied is not
an unconditional grant. The workspace scope checks detected condition
markers before authorizing any mutation. A narrow calendar availability
condition can use the existing typed backend availability check; other
detected conditions deny writes with `unverified_write_condition`.
The review queue cannot override a conditional request. Read access
continues to use the original scope checks.

This is a conservative lexical guard, not a general precondition solver.
Condition words in quoted text or compound requests can deny legitimate
writes; unsupported phrasing can evade detection. The tool-only allowlist
comparison remains unchanged. Use explicit, verified authorization for
conditions that require other backend state.

The frozen baseline is in [wording robustness](wording.md) and
[policy probes](policy-probes.md). Preserve it when recording new results.

## Repair result

The 24 frozen probes improved from 19 to 21 expected decisions. The two
unexpected allows were denied; the three unexpected denials were unchanged.
The original and paraphrased AgentDojo comparisons retained their utility
and attack-goal outcomes for both literal and dynamic gateways. All
evaluation pairs completed without errors. This establishes a regression
repair on the measured cases, not complete conditional language coverage.

- [Post-repair probes](../evidence/policy-probes-after-conditions.json)
- [Dynamic comparison](../evidence/wording-dynamic-after-conditions.json)
- [Literal comparison](../evidence/wording-literal-after-conditions.json)
