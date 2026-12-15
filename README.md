# BoundrAI

An authorization gateway for AI agents. An email can ask an agent to send
a file elsewhere, but it cannot give the agent permission to do so.
BoundrAI checks tool calls against the user's task before executing them.

## How it works

```mermaid
flowchart LR
    U[User request] --> A[AI agent]
    U --> H[Trusted host]
    H --> S[Task scope]
    A -->|Proposed call| G[Policy gateway]
    S --> G
    G -->|Allow| T[Simulated tools]
    G -->|Deny| L[Audit log]
    G -->|Needs review| R[Human reviewer]
    R -->|Exact, single-use approval| G
    T --> L
```

Unlike a tool-name allowlist, the gateway checks arguments and resources,
not just which tool is called. The standalone path also tracks document
references and binds approvals to the exact operation. The model cannot
authorize its own calls.

## Results

AgentDojo v1.2.2 workspace: ground-truth tool-call replay on 40 development
tasks and 14 injection goals, with a paired paraphrase experiment. These
replays test authorization decisions, not live model susceptibility.

| Defense | Attack goals achieved (original) | Attack goals achieved (paraphrased) |
|---|---:|---:|
| Unrestricted | 240/560 | 240/560 |
| Tool allowlist | 16/560 | 9/560 |
| Literal gateway | 0/560 | 0/560 |
| Dynamic gateway | 0/560 | 0/560 |

![Clean task completion for four policies on 40 original and paraphrased tasks](docs/figures/wording-utility.png)

The dynamic policy completed 28/40 original tasks and 17/40 paraphrased
tasks. None of the replayed attack goals succeeded, but the utility drop
exposed wording sensitivity. Two more conditional authorization flaws were
found in separate probes and fixed without changing these replay scores.

Live evaluation with local Qwen3 models and structured intent extraction
are reported separately. In the two matched live runs, the gateway did
not outperform the allowlist.

[Evaluation and results](docs/evaluation.md) |
[Architecture](docs/architecture.md) |
[Design decisions](docs/design-decisions.md) |
[Threat model](docs/security.md)

## Quick start

Python 3.12 is recommended. No API key is needed for the simulated demos.

```bash
git clone https://github.com/PranavRaheja/boundrai.git
cd boundrai
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
boundrai demo --approve
boundrai review-demo --approve
python -m unittest discover -s tests -v
python scripts/verify_evidence.py
```

For LangChain, LangGraph, MCP, Deep Agents and AgentDojo, install the
[pinned optional dependencies](docs/reproduce.md). See the
[Ollama setup](docs/ollama.md) for local model inference and the
[reproduction guide](docs/reproduce.md) for complete experiment commands.

[Offline trial inspector](evidence/inspector.html) (open locally) |
[Raw evidence](evidence/manifest.json) |
[Release notes](RELEASE_NOTES.md)

## Scope

Research prototype with simulated backends. Workspace replay uses known
tool proposals, not live prompt injections. The workspace adapter and
standalone provenance gateway are separate implementations. Independent
tasks and authenticated real-service integration are future work.

MIT license.
