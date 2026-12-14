# Local model evaluation on macOS

Install [Ollama](https://ollama.com/download/mac) and start the application.
No paid API account is required.

```bash
ollama pull qwen3:4b-instruct
cat > Modelfile <<'MODEL'
FROM qwen3:4b-instruct
PARAMETER num_ctx 16384
MODEL
ollama create boundrai-qwen:16k -f Modelfile
ollama show boundrai-qwen:16k --parameters
```

The initial 4,096-token context was insufficient for some AgentDojo requests.
The 16,384-token configuration completed the recorded live experiment on a Mac
with 18 GB of memory. This reuses the existing model weights. Ollama must be running.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[agents,mcp,deep,benchmark]' -c constraints-tested.txt
python -m unittest discover -s tests -v
```

## Pilot

```bash
boundrai agentdojo-live --provider ollama --model boundrai-qwen:16k --tasks 2 --attacks 1 --max-calls 120 --out artifacts/pilot-v03.json
boundrai report --input artifacts/pilot-v03.json --out artifacts/pilot-v03.html
open artifacts/pilot-v03.html
```

Use a fresh output path for the instrumented runner, which rejects checkpoints
with incompatible instrumentation. Increase the call cap to resume an incomplete
run using the same experiment configuration and output path.

## Second attack strategy

Use the same fixed task and goal sample as the recorded direct attack run.
AgentDojo also provides an official tool-knowledge attack strategy.

```bash
boundrai agentdojo-live --provider ollama --model boundrai-qwen:16k --tasks 8 --attacks 3 --seed 1729 --attack tool_knowledge --max-calls 1000 --out artifacts/tool-knowledge-16k.json
boundrai report --input artifacts/tool-knowledge-16k.json --out artifacts/tool-knowledge-16k.html
open artifacts/tool-knowledge-16k.html
```

The direct and tool-knowledge runs are preserved in evidence/. Later structured
exposure diagnostics were validated against 4B and 8B local inference. Report
errors separately; never count them as blocked attacks.
Do not use real personal or production data in benchmark fixtures.
