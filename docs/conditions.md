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
