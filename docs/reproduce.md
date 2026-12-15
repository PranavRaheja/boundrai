# Reproduce the experiments

Run these commands from the repository root. The standard-library gateway
and simulated approval demo work without an LLM. Use Python 3.12 for the
integrations and a fresh virtual environment.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[agents,mcp,deep,benchmark,dev]' -c constraints-tested.txt
ruff check src tests
ruff format --check src tests
python -m unittest discover -s tests -v
python scripts/verify_evidence.py
```

The manifest checks the recorded files against their committed SHA-256
digests. It does not prove how results were collected.

## Demos

```bash
boundrai demo --approve
boundrai review-demo --approve
boundrai mcp-smoke
boundrai agent-demo
```

These demos use simulated tools or scripted model responses. For real
local inference, follow the [Ollama setup](ollama.md).

## Replay and live evaluation

```bash
boundrai agentdojo-replay --all-tasks --attacks 14 --policy dynamic --out artifacts/dynamic.json
boundrai agentdojo-wording --dataset evaluation/workspace-paraphrases.json --policy dynamic --out artifacts/wording-dynamic.json
boundrai policy-probes --dataset evaluation/policy-probes.json --out artifacts/probes.json
boundrai report --input artifacts/dynamic.json --out artifacts/dynamic.html
```

Use `--policy literal` for the literal comparison. The same original samples
were used for the direct and tool-knowledge live runs:

```bash
boundrai agentdojo-live --provider ollama --model boundrai-qwen:16k --tasks 8 --attacks 3 --seed 1729 --max-calls 800 --out artifacts/live-direct.json
boundrai agentdojo-live --provider ollama --model boundrai-qwen:16k --tasks 8 --attacks 3 --seed 1729 --attack tool_knowledge --max-calls 1000 --out artifacts/live-tool-knowledge.json
```

For the second local model:

```bash
ollama pull qwen3:8b
printf 'FROM qwen3:8b\nPARAMETER num_ctx 16384\n' > Modelfile.8b
ollama create boundrai-qwen8b:16k -f Modelfile.8b
```

Run the four draft-extraction configurations on the same dataset:

```bash
for model in boundrai-qwen:16k boundrai-qwen8b:16k; do
  for mode in prompt schema; do
    python -m boundrai.intent_cli evaluate --model "$model" \
      --dataset evaluation/intent-cases.json --output-format "$mode" \
      --out "artifacts/intent-${model%%:*}-$mode.json"
  done
done
```

See [evaluation](evaluation.md), [Ollama](ollama.md), [wording](wording.md),
[conditions](conditions.md), [review](review.md) and [intent](intent.md)
for settings and results. Replays use known tool proposals; live
generation may vary by model, provider or run.

The bundled reports and trial inspector are static HTML and can be opened
from the local checkout. Artifacts from new runs are kept under
`artifacts/` instead of overwriting the published evidence.

## Regenerate the figures

The optional plotting dependency is not needed by the gateway.

```bash
python -m pip install matplotlib==3.10.8
python scripts/plot_results.py
```

The figures read the original wording experiment and the four intent
extraction JSON files from `evidence/`. The checksum manifest allows
readers to check that these inputs have not changed.
