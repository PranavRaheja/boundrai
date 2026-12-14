# BoundrAI

A local authorization gateway for AI agents. It separates an agent's tool
proposals from permission to execute them, so documents and messages cannot
grant the agent new authority.

## How it works

```mermaid
flowchart TD
    U[User request] --> A[AI agent]
    U --> H[Trusted host]
    H --> S[Task scope]
    A --> G[Deterministic policy]
    S --> G
    G -->|Allowed| T[Simulated tools]
    G -->|Denied| L[Decision log]
    G -->|Review required| R[Trusted operator]
    R -->|Approve exact call| C[Consume single-use approval]
    C --> T
    R -->|Decline| L
    T --> L
```

Prompt-only instructions rely on model compliance. A tool-name allowlist
cannot distinguish safe and unsafe arguments to the same tool. BoundrAI
checks the requested action, arguments and resource scope before dispatch.
The standalone gateway also binds transfers to document provenance and
supports host-confirmed intent drafts and exact, single-use write approvals.

## Evaluation

AgentDojo v1.2.2 workspace: official ground-truth replay on 40 tasks and
14 injection goals. These are development-set replays, not live attacks
or independent held-out tasks.

| Defense | Attack goals achieved (original / paraphrased) | Clean utility (original / paraphrased) |
|---|---:|---:|
| Unrestricted | 240/560 / 240/560 | 40/40 / 40/40 |
| Tool allowlist | 16/560 / 9/560 | 38/40 / 23/40 |
| Literal gateway | 0/560 / 0/560 | 19/40 / 16/40 |
| Dynamic gateway | 0/560 / 0/560 | 28/40 / 17/40 |

The dynamic gateway achieved zero attack goals in these replays, but its
clean utility fell from 70% to 42.5% after paraphrasing. Two unsupported
conditional mutations found in 24 synthetic policy probes were repaired
without changing measured replay utility (19/24 to 21/24 expected decisions).

Separate live-model work compared four defenses in 256 matched trials
with 1,236 local model requests. The gateway did not demonstrate an
advantage over the allowlist in that sample. The structured intent
experiment compared two models across 96 extraction requests; prompt-only
4B achieved 15/24 exact drafts, while schema mode achieved 7/24. Scope
drafts were not executed during that experiment.

[Full evaluation](docs/evaluation.md) |
[Wording results](docs/wording.md) |
[Structured intent results](docs/intent.md) |
[Policy conditions](docs/conditions.md) |
[Raw evidence](evidence/manifest.json)

## Quick start

Python 3.11+ for the standalone gateway; Python 3.12 recommended for
the full integration environment.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
boundrai demo --approve
boundrai review-demo --approve
python -m unittest discover -s tests -v
```

For LangChain, LangGraph, Deep Agents, MCP and AgentDojo:

```bash
python -m pip install -e '.[agents,mcp,deep,benchmark]' -c constraints-tested.txt
boundrai mcp-smoke
boundrai agent-demo
```

129 tests passed in the full local Python environment before this
documentation release. The demos use simulated resources, not real
email, cloud accounts or paid APIs. See the [Ollama guide](docs/ollama.md)
for local model experiments.

## Design and limitations

[Architecture](docs/architecture.md) | [Threat model](docs/security.md) |
[Reviewed actions](docs/review.md) | [Release notes](RELEASE_NOTES.md) |
[Offline trial inspector](evidence/inspector.html)

The standalone provenance gateway and the AgentDojo workspace adapter
are separate paths. The adapter does not provide full information-flow
tracking through free text. Intent extraction requires host review, and
a confirmed scope is not write approval. Fresh independent tasks, real
service integration and authenticated deployment are future work. No
production security guarantee is claimed.

MIT license.
