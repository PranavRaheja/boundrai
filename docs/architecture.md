# Architecture

The agent proposes actions. A trusted host establishes the scope and the runtime evaluates each
proposal before calling a backend. The agent has no API to enlarge a scope or approve its own action.

## Two execution paths

| Module | Responsibility |
|---|---|
| `models.py`, `gateway.py` | Typed document references, source/destination restrictions, schema validation, redacted audit |
| `approvals.py` | SQLite approval lifecycle, expiry, fingerprint and atomic conditional consumption |
| `intent.py`, `intent_cli.py`, `intent_schema.py` | Untrusted structured intent drafts, local extraction, host confirmation and extraction evaluation |
| `sandbox.py` | Simulated document, note, URL and message backend |
| `agents.py` | LangChain/LangGraph and Deep Agents demonstrations |
| `mcp_server.py` | Local read-only MCP server and client smoke test |
| `scope_compiler.py` | Fixed parser of the original AgentDojo user request |
| `conditions.py` | Conservative detection of unsupported write preconditions |
| `dynamic_policy.py` | Runtime selectors from structured backend metadata, per-operation grants |
| `experiment.py` | Official AgentDojo workspace runtime, replay and live evaluation |
| `workspace_review.py`, `host_review_eval.py` | Exact-call review queue and operator-assisted workspace replay |
| `exposure.py`, `evaluation_audit.py` | Exposure diagnostics and paired outcomes |
| `report.py`, `inspector.py` | Escaped HTML report and offline interactive trial inspection |

The standalone gateway is a simulated capability-based design. The AgentDojo adapter is a separate
implementation for the benchmark's existing tool schemas. It enforces argument policy and includes
a host-only review queue using the shared SQLite approval store. It does not implement
the standalone document-reference and transformation system.

## Standalone authorization

1. Validate the tool name, exact field set, types and length.
2. Resolve a server-issued data reference to an immutable document snapshot; transformations preserve
   lineage and sensitivity. Arbitrary model-generated strings cannot be promoted to trusted references.
3. Check exact source, destination and action against the scope.
4. If required, generate a pending approval bound to the task, requester, scope, call and content.
5. An independent reviewer grants it through a trusted host interface.
6. Atomically consume the approval in SQLite before executing; deny reuse, expiry or fingerprint mismatch.
   Failed backend execution does not restore authorization.
7. Record outcome without raw document data, arguments or tokens.

The default database is in-memory. A host can provide a file-backed approval store for durable
consumption. The document vault itself is task-local. There is no distributed transaction across
SQLite and an external service.

## Reviewed structured intent

The model sees the original request and known simulated document IDs, not retrieved document
content or tool results. A typed proposal is validated, shown to the host and confirmed by its
exact digest before a task scope is created. Scope confirmation does not grant mutation approvals.
The prompt-only and schema-constrained generation modes both use the same local validator.
See [intent extraction results](intent.md).

## Workspace adapter

The same original user prompt generates the tool-name allowlist and argument policy. Structured file,
calendar and contact metadata from successful simulated calls can bind explicit selectors to IDs.
File mutation targets are operation-specific, the largest-file selector is frozen, and the adapter
permits at most one unattended execution of each mutation tool per task. Each reviewed email
recipient requires an independent exact-call approval, capped at 20 reviewed recipients per task.
The operator review method is not an agent tool. Body text does not grant permission.
Unsupported or ambiguous requests may be denied. The parser is not a general authorization language.

## Deployment

The MCP service is local stdio with a fixed simulated read-only scope. The agent demonstrations use
in-process tool calls; the Deep Agents demo uses an ephemeral state backend. Neither is an OS sandbox.
A real deployment needs authenticated identities, service credentials only behind the reference monitor,
isolated model execution, a reviewed scope UI and protected audit storage.

## Where authorization happens

```mermaid
flowchart TD
    subgraph standalone[Standalone demo]
        A[User request] --> B[Host or model draft]
        B --> C[Host confirms scope]
        C --> D[Document-reference gateway]
        E[Agent proposal] --> D
        D --> F[Simulated backend]
    end
    subgraph workspace[AgentDojo workspace]
        P[Original task] --> Q[Fixed scope compiler]
        Q --> R[Workspace argument policy]
        V[Runtime tool proposal] --> R
        R --> W[Benchmark backend]
    end
    D -->|Reviewed mutation| J[SQLite approval store]
    R -->|Review policy| J
    K[Trusted operator] --> J
    J -->|Consume before dispatch| D
    J -->|Consume before dispatch| R
```

The diagram shows the two paths separately because the reference vault is
not a feature of the workspace adapter. The approval store is shared code,
not a shared database across experiments.
