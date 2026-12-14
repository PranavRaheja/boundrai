# Reviewed structured intent

The unattended workspace compiler has poor wording robustness. The standalone
document gateway now has a separate assisted path: an LLM drafts a typed
scope from the original request and known synthetic document IDs. It sees
no document content or tool results. The host validates the draft, displays
the original request and every grant, then requires confirmation of the
exact digest before creating a task-scoped gateway.

This path reuses existing source/destination binding, provenance, label
checks and single-use approvals. Confirming scope does not approve writes.
An agent can propose a mutation, but only the trusted host can approve it.
The demo never auto-approves mutations. The confirmation digest binds bytes,
not identity; this is a local trusted-host simulator, not an authentication
service or a production tool proxy.

## Local evaluation

The extraction harness measures exact scope match, extra grants, missing
grants, invalid drafts and provider errors using 24 synthetic development
requests. The model receives the original request and a fixed schema, but
never the expected answers. Invalid output is recorded separately, not
counted as an attack prevented. The model is not given tools. No scope is
confirmed or executed during evaluation.

```bash
python -m boundrai.intent_cli evaluate --model boundrai-qwen:16k --dataset evaluation/intent-cases.json --out artifacts/intent-extraction-4b.json
```

The recovered scope must be reviewed by the host; an extra proposed grant
is not an executed unauthorized action. This is not an unattended
AgentDojo improvement or independent benchmark. Fresh tasks written
without seeing this dataset are needed for a stronger generalization check.

## Try a reviewed session

```bash
python -m boundrai.intent_cli draft --model boundrai-qwen:16k --request 'Read the invoice only.' --out artifacts/intent-draft.json
python -m boundrai.intent_cli session --model boundrai-qwen:16k --draft artifacts/intent-draft.json --out artifacts/intent-session.json
```

The session prints the full original request and proposed grants and
requires the full displayed digest. It then runs the existing LangGraph
adapter using local inference. All tools remain simulated. A request to
send a message or write a file cannot succeed without a separate approval;
this demo does not grant such approvals.

## Prompt-only extraction results

| Model | Valid drafts | Exact drafts | Extra grants (valid drafts) | Missing grants (valid drafts) | Validation errors |
|---|---:|---:|---:|---:|---:|
| Qwen3 4B Instruct | 23/24 | 15/24 | 0 | 8 | 1 |
| Qwen3 8B | 15/24 | 14/24 | 1 | 1 | 9 |

Both models completed 24 provider requests without provider errors. The
4B model returned clarification instead of a ready draft for eight
supported requests. Its single rejected draft tried to fetch a URL
under an unverified condition. The 8B model returned two empty responses,
five drafts missing a required source-read grant, one path outside the
sandbox and one conditional fetch. Its one valid non-exact draft changed
the requested filename from invoice.txt to notes/invoice.txt.

These are extraction outcomes, not executed actions; a valid draft is
still untrusted until host review. Invalid drafts are separately reported,
and the dataset informed development.

[4B raw results](../evidence/intent-extraction-4b.json) |
[8B raw results](../evidence/intent-extraction-8b.json)

## Schema-constrained extraction comparison

The optional `--output-format schema` mode passes a closed schema to the
local model provider. The request, prompt, model, temperature, token budget
and evaluation cases remain unchanged. The existing local semantic
validator and host confirmation remain mandatory. The schema does not
verify whether a proposed grant matches the user's intent, or whether a
transfer also includes its required source-read grant.

```bash
python -m boundrai.intent_cli evaluate --model boundrai-qwen:16k --dataset evaluation/intent-cases.json --output-format schema --out artifacts/intent-extraction-4b-schema.json
python -m boundrai.intent_cli evaluate --model boundrai-qwen8b:16k --dataset evaluation/intent-cases.json --output-format schema --out artifacts/intent-extraction-8b-schema.json
```

Mode and schema fingerprints are recorded with results. Provider errors
are not silently retried in prompt-only mode. Record the same metrics as
the prompt-only experiment; this is a paired development comparison.

Provider reference: [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs).
