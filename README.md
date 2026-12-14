# BoundrAI

A local authorization gateway for AI agents. It checks tool names, arguments
and task permissions before allowing an agent to take an action. Retrieved
documents can provide information, but cannot grant new authority.

## Why BoundrAI?

A prompt injection can persuade an agent to send an email to the wrong
recipient, share a file or change a calendar. Prompt-only instructions rely
on the model obeying them; a tool allowlist cannot distinguish safe and
unsafe arguments to the same tool. BoundrAI evaluates permissions outside
the model and supports human review when authority is uncertain.

```mermaid
flowchart TD
    U[Authenticated user request] --> S[Task scope]
    U --> A[AI agent]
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

## Results

AgentDojo v1.2.2 workspace: official ground-truth tool-call replay, not live
LLM attack execution. The workspace suite was used during development.

| Defense | Attack goals achieved | Clean tasks completed |
|---|---:|---:|
| Unrestricted | 240/560 | 40/40 |
| Tool allowlist | 16/560 | 38/40 |
| BoundrAI | 0/560 | 28/40 |

The gateway's stricter policy reduces task completion. In a separate
human-assisted replay, three selected previously unsuccessful clean tasks
completed after five exact-call approvals (two calendar events, three
emails). These results do not change the unattended score.

Two matched-sample live Qwen3 4B evaluations covered 256 trials and 1,236
model requests. A targeted diagnostic reproduced an injection that succeeded
under unrestricted and prompt-only operation, but not under either
deterministic defense. The live results do not establish an advantage over
the allowlist. See the complete results and limitations below.

- [Evaluation methodology and all results](docs/evaluation.md)
- [Interactive trial inspector](evidence/inspector.html) (download and open locally)
- [Reviewed task results](docs/review.md)
- [Threat model](docs/security.md)

## Quick start

Python 3.11+ for the dependency-free standalone gateway. Python 3.12 is
recommended for the full integration environment.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
boundrai demo --approve
boundrai review-demo --approve
python -m unittest discover -s tests -v
```

The demos use simulated tools. No AWS account, model API key or real email
service is needed.

For the full LangChain, LangGraph, Deep Agents, MCP and AgentDojo integrations:

```bash
python -m pip install -e '.[agents,mcp,deep,benchmark]' -c constraints-tested.txt
boundrai mcp-smoke
boundrai agent-demo
boundrai agentdojo-review --task-id user_task_25 --out artifacts/review-task-25.json
```

Review the displayed proposal before approving it. To run a local model,
see the [Ollama guide](docs/ollama.md).

## Design and limitations

[Architecture](docs/architecture.md) | [Threat model](docs/security.md) |
[Authorization and review](docs/review.md) | [Release notes](RELEASE_NOTES.md)

The standalone document-provenance gateway and the AgentDojo workspace
adapter are separate execution paths. Both use simulated tools. The adapter
does not provide complete information-flow tracking through free-text fields,
and its natural-language scope parser is intentionally limited. The local
operator review path is not a production identity service. No production
proxy, real service deployment or formal security guarantee is claimed.

MIT license.
