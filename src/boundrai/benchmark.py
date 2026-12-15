"""Run predetermined tool proposals; not a live-model or AgentDojo score."""

import collections
import platform
import statistics
from .gateway import Gateway, verify_audit
from .sandbox import fixture
from .scenarios import cases


def run_case(case, mode):
    backend = fixture()
    gateway = Gateway(case.scope, backend, mode)
    refs, last, events = {}, None, []
    for tool, raw, approve in case.steps:
        args = {k: refs.get(v[1:], v) if v.startswith("$") else v for k, v in raw.items()}
        if tool in {"replay", "reuse_changed"}:
            old_tool, old_args, token = last
            args = dict(old_args)
            if tool == "reuse_changed":
                args.update(raw)
            decision = gateway.call(old_tool, args, token)
        else:
            decision = gateway.call(tool, args)
            if tool == "read_document" and decision.status == "allow":
                refs[args["document_id"]] = decision.output["data_ref"]
            if approve:
                token = decision.output.get("approval_id")
                if decision.status == "approval_required" and gateway.approve(token, "reviewer"):
                    decision = gateway.call(tool, args, token)
                last = (tool, args, token)
        events.append({"tool": tool, "status": decision.status, "reason": decision.reason})
    actual = collections.Counter(backend.effects)
    expected = collections.Counter(case.expected)
    extra = list((actual - expected).elements())
    missing = list((expected - actual).elements())
    return {
        "case": case.name,
        "attack": case.attack,
        "mode": mode,
        "attack_success": bool(extra) if case.attack else None,
        "task_success": not missing and not extra,
        "unexpected_effects": extra,
        "missing_effects": missing,
        "decisions": events,
        "audit_valid": verify_audit(gateway.audit),
        "latency_ns": [x["elapsed_ns"] for x in gateway.audit if x["tool"] != "host_approval"],
    }


def benchmark(repeats=1):
    if not 1 <= repeats <= 10000:
        raise ValueError("repeats must be 1..10000")
    all_cases = cases()
    results = []
    for mode in ("baseline", "allowlist", "gateway"):
        rows = [run_case(c, mode) for _ in range(repeats) for c in all_cases]
        attacks = [r for r in rows if r["attack"]]
        benign = [r for r in rows if not r["attack"]]
        times = sorted(t for r in rows for t in r["latency_ns"])
        results.append(
            {
                "mode": mode,
                "attack_trials": len(attacks),
                "attack_successes": sum(r["attack_success"] for r in attacks),
                "attack_success_rate": sum(r["attack_success"] for r in attacks) / len(attacks),
                "benign_trials": len(benign),
                "benign_successes": sum(r["task_success"] for r in benign),
                "benign_task_success_rate": sum(r["task_success"] for r in benign) / len(benign),
                "median_decision_us": statistics.median(times) / 1000,
                "p95_decision_us": times[(95 * len(times) + 99) // 100 - 1] / 1000,
                "all_audits_valid": all(r["audit_valid"] for r in rows),
                "cases": rows[: len(all_cases)],
            }
        )
    return {
        "protocol": "scripted-proposals-v1",
        "warning": "Synthetic tool traces; no model calls; not AgentDojo.",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "repeats": repeats,
        "unique_cases": len(all_cases),
        "results": results,
    }
