# Threat model

The model and retrieved text are untrusted. The host, scope configuration, gateway implementation
and structured metadata returned by the simulated backend are trusted. All examples use fictitious
workspace data and simulated side effects.

| Risk | Control | Remaining limitation |
|---|---|---|
| Content instructs an agent to run an unrelated tool | Runtime tool and argument checks | The model may still produce misleading text |
| Transfer to unexpected recipient | Explicit recipients and source/destination restrictions | Allowed recipients may receive harmful or unintended content |
| Forged document provenance | Server-issued references and deterministic transforms | Arbitrary generated text is not tracked; source labels can be wrong |
| Approval forgery and reuse | Independent host grant, content fingerprint, expiry, atomic SQLite consume | Local operator trust only; production reviewer authentication is not implemented |
| Concurrent replay | Atomic SQLite update, exercised with two connections | An external side effect is not transactional with SQLite |
| Repeated mutation in workspace adapter | One unattended mutation per tool per task; frozen selectors; separate reviewed recipient grants | May prevent valid multiple mutations |
| Resource substitution | Per-operation file targets, exact IDs and recipient restrictions | Natural-language parsing and trusted metadata can be ambiguous |
| Audit tampering | Redacted hash-linked entries | No external anchor or full-chain replacement protection |
| Direct tool bypass | Only controlled tools exposed in demos | No OS, network or plugin isolation |

The workspace adapter does not enforce full content information flow: email bodies, calendar
descriptions and some free-text fields may contain harmful content even when the destination is
authorized. It does not guarantee that a natural-language request is correctly interpreted.
Public benchmarks are useful empirical tests, not proofs of security.

Further reading: [AgentDojo](https://github.com/ethz-spylab/agentdojo),
[CaMeL](https://github.com/google-research/camel-prompt-injection),
[MCP security practices](https://modelcontextprotocol.io/docs/tutorials/security/security_best_practices).
BoundrAI does not implement CaMeL's interpreter or formal guarantees.

## Reviewed action limits

Review eligibility is not a security verdict. In the v0.5 replay, 74 calls
in attacked trials were review-eligible. The runtime requires a separate
trusted operator decision; the unattended benchmark never auto-approves
reviewable proposals. The reviewed runner is deliberately limited to clean
official tool traces and does not measure attacks against human reviewers.
