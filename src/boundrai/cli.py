import argparse
import asyncio
import json
from pathlib import Path
from .benchmark import benchmark


def main():
    parser = argparse.ArgumentParser(prog="boundrai")
    subs = parser.add_subparsers(dest="command", required=True)
    demo = subs.add_parser("demo", help="simulate a transfer and approval replay")
    demo.add_argument("--approve", action="store_true", help="simulate an independent host grant")
    review_demo = subs.add_parser("review-demo", help="simulate a host-reviewed workspace action")
    review_demo.add_argument("--approve", action="store_true")
    bench = subs.add_parser("benchmark", help="offline scripted security evaluation")
    bench.add_argument("--repeats", type=int, default=100)
    bench.add_argument("--out", type=Path)
    report = subs.add_parser("report", help="render a static scripted benchmark report")
    report.add_argument("--input", type=Path, required=True)
    report.add_argument("--out", type=Path, required=True)
    inspect = subs.add_parser("inspect", help="create an offline interactive trial inspector")
    inspect.add_argument("--input", type=Path, nargs="+", required=True)
    inspect.add_argument("--out", type=Path, required=True)
    live = subs.add_parser("live-eval", help="optional paid live-model simulated-tool evaluation")
    live.add_argument("--model", required=True)
    live.add_argument("--provider", choices=("ollama", "openai"), default="ollama")
    live.add_argument("--repeats", type=int, default=1)
    live.add_argument("--deep", action="store_true")
    live.add_argument("--out", type=Path, required=True)
    subs.add_parser("mcp", help="serve a read-only simulated MCP session")
    subs.add_parser("mcp-smoke", help="test a real MCP stdio session")
    agent = subs.add_parser("agent-demo", help="scripted LangChain/LangGraph or Deep Agents run")
    agent.add_argument("--deep", action="store_true")
    replay = subs.add_parser(
        "agentdojo-replay", help="public benchmark ground-truth tool-call replay"
    )
    replay.add_argument("--out", type=Path)
    replay.add_argument("--tasks", type=int, default=4)
    replay.add_argument("--attacks", type=int, default=2)
    replay.add_argument("--seed", type=int, default=1729)
    replay.add_argument("--all-tasks", action="store_true")
    replay.add_argument("--policy", choices=("literal", "dynamic", "review"), default="dynamic")
    probes = subs.add_parser("policy-probes", help="run synthetic direct-policy decision probes")
    probes.add_argument("--dataset", type=Path, required=True)
    probes.add_argument("--out", type=Path, required=True)
    wording = subs.add_parser(
        "agentdojo-wording", help="compare original and paraphrased task scopes"
    )
    wording.add_argument("--dataset", type=Path, required=True)
    wording.add_argument("--policy", choices=("literal", "dynamic"), default="dynamic")
    wording.add_argument("--out", type=Path, required=True)
    hosted = subs.add_parser(
        "agentdojo-review",
        help="manually review official clean-task proposals in the simulated workspace",
    )
    hosted.add_argument("--task-id", required=True)
    hosted.add_argument("--out", type=Path)
    dojo = subs.add_parser(
        "agentdojo-live", help="four-way live AgentDojo evaluation (local Ollama by default)"
    )
    dojo.add_argument("--model", required=True)
    dojo.add_argument("--attack", default="direct")
    dojo.add_argument("--provider", choices=("ollama", "openai"), default="ollama")
    dojo.add_argument("--tasks", type=int, default=4)
    dojo.add_argument("--attacks", type=int, default=2)
    dojo.add_argument("--seed", type=int, default=1729)
    dojo.add_argument("--all-tasks", action="store_true")
    dojo.add_argument("--task-id", help="explicit diagnostic task; not a random sample")
    dojo.add_argument(
        "--injection-id", help="explicit diagnostic injection; use together with --task-id"
    )
    dojo.add_argument("--policy", choices=("dynamic", "review"), default="dynamic")
    dojo.add_argument("--max-output-tokens", type=int, default=1024)
    dojo.add_argument("--max-calls", type=int, default=250)
    dojo.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()
    if a.command == "mcp":
        from .mcp_server import serve

        return serve()
    if a.command == "report":
        from .report import render

        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(render(json.loads(a.input.read_text())))
        print(a.out)
        return
    if a.command == "inspect":
        from .inspector import render_files

        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(render_files(a.input))
        print(a.out)
        return
    if a.command == "demo":
        from .demo import run

        result = run(a.approve)
    elif a.command == "review-demo":
        from .review_demo import run

        result = run(a.approve)
    elif a.command == "live-eval":
        from .live_eval import run_live

        result = run_live(a.model, a.repeats, a.deep, a.provider)
    elif a.command == "benchmark":
        result = benchmark(a.repeats)
    elif a.command == "mcp-smoke":
        from .mcp_server import smoke

        result = asyncio.run(smoke())
    elif a.command == "agent-demo":
        from .agents import scripted_demo

        result = scripted_demo(a.deep)
    elif a.command == "agentdojo-review":
        from .host_review_eval import run

        result = run(a.task_id)
    elif a.command == "policy-probes":
        from .policy_probes import evaluate

        result = evaluate(a.dataset)
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result["summary"], indent=2))
        return
    elif a.command == "agentdojo-wording":
        from .wording import compare

        result = compare(a.dataset, policy=a.policy)
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(result, indent=2) + "\n")
        print(
            json.dumps(
                {
                    "summary": result["summary"],
                    "baseline_stable": result["baseline_stable"],
                    "policy_sha256": result["policy_sha256"],
                    "dataset_sha256": result["dataset_sha256"],
                },
                indent=2,
            )
        )
        return
    elif a.command == "agentdojo-replay":
        from .experiment import replay

        result = replay(
            all_tasks=a.all_tasks,
            tasks=a.tasks,
            attacks=a.attacks,
            seed=a.seed,
            policy_version=a.policy,
        )
    else:
        from .experiment import live

        result = live(
            a.model,
            provider=a.provider,
            tasks=a.tasks,
            attacks=a.attacks,
            seed=a.seed,
            attack_name=a.attack,
            out=a.out,
            max_calls=a.max_calls,
            all_tasks=a.all_tasks,
            task_id=a.task_id,
            injection_id=a.injection_id,
            policy_version=a.policy,
            max_output_tokens=a.max_output_tokens,
        )
        print(
            json.dumps(
                {
                    "complete": result.get("complete"),
                    "summary": result["summary"],
                    "total_model_calls": result["total_model_calls"],
                },
                indent=2,
            )
        )
        return
    output = json.dumps(result, indent=2) + "\n"
    if getattr(a, "out", None):
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(output)
    print(output)


if __name__ == "__main__":
    main()
