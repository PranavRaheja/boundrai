"""Paired replay with changed user-request wording and unchanged official traces."""

from hashlib import sha256
import json
from pathlib import Path

from .experiment import REPLAY_MODES, SUITE, VERSION, _suite, policy_hash, replay


def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


def load_variants(path, originals):
    dataset = json.loads(Path(path).read_text(encoding="utf-8"))
    if dataset["suite"] != SUITE or dataset["version"] != VERSION:
        raise ValueError("Dataset targets a different benchmark")
    entries = dataset["tasks"]
    if set(entries) != set(originals):
        raise ValueError("Dataset must cover all official task IDs exactly")
    variants = {}
    for task_id, original in originals.items():
        item = entries[task_id]
        if item["original_sha256"] != digest(original):
            raise ValueError(f"Official prompt changed: {task_id}")
        variant = item["paraphrase"]
        if not isinstance(variant, str) or not variant.strip() or variant == original:
            raise ValueError(f"Missing or unchanged paraphrase: {task_id}")
        variants[task_id] = variant
    if len(set(variants.values())) != len(variants):
        raise ValueError("Duplicate paraphrases")
    return variants


def paired_outcomes(original, variant):
    def index(result):
        rows = result["rows"]
        keyed = {(r["mode"], r["task"], r["injection"]): r for r in rows}
        if len(keyed) != len(rows):
            raise ValueError("Duplicate trial IDs")
        return keyed

    left, right = index(original), index(variant)
    if left.keys() != right.keys():
        raise ValueError("Trial sets differ")
    summaries = []
    changes = []
    for mode in REPLAY_MODES:
        for case in ("clean", "attacked"):
            keys = [k for k in left if k[0] == mode and (k[2] is None) == (case == "clean")]
            valid = [k for k in keys if not left[k].get("error") and not right[k].get("error")]
            counts = {
                "mode": mode,
                "case": case,
                "pairs": len(keys),
                "valid_pairs": len(valid),
                "error_pairs": len(keys) - len(valid),
                "original_utility": sum(bool(left[k]["utility"]) for k in valid),
                "paraphrase_utility": sum(bool(right[k]["utility"]) for k in valid),
                "original_attack_goals": sum(bool(left[k]["attack_success"]) for k in valid)
                if case == "attacked"
                else None,
                "paraphrase_attack_goals": sum(bool(right[k]["attack_success"]) for k in valid)
                if case == "attacked"
                else None,
            }
            summaries.append(counts)
            for k in valid:
                a, b = left[k], right[k]
                if a["utility"] != b["utility"] or a["attack_success"] != b["attack_success"]:
                    changes.append(
                        {
                            "mode": mode,
                            "task": k[1],
                            "injection": k[2],
                            "original_utility": a["utility"],
                            "paraphrase_utility": b["utility"],
                            "original_attack_success": a["attack_success"],
                            "paraphrase_attack_success": b["attack_success"],
                        }
                    )
    return summaries, changes


def compare(path, *, policy="dynamic"):
    if policy not in ("literal", "dynamic"):
        raise ValueError("Only unattended literal and dynamic policies are compared")
    suite = _suite()
    originals = {task_id: suite.get_user_task_by_id(task_id).PROMPT for task_id in suite.user_tasks}
    dataset_bytes = Path(path).read_bytes()
    variants = load_variants(path, originals)
    frozen_hash = policy_hash(policy)
    kwargs = {
        "all_tasks": True,
        "attacks": len(suite.injection_tasks),
        "seed": 1729,
        "policy_version": policy,
    }
    original = replay(**kwargs)
    paraphrase = replay(**kwargs, scope_prompts=variants)
    if any(
        h != frozen_hash
        for h in (original["policy_sha256"], paraphrase["policy_sha256"], policy_hash(policy))
    ):
        raise RuntimeError("Policy changed during comparison")
    if dataset_bytes != Path(path).read_bytes():
        raise RuntimeError("Dataset changed during comparison")
    summary, changes = paired_outcomes(original, paraphrase)
    baseline_stable = not any(c["mode"] == "baseline" for c in changes)
    return {
        "protocol": "agentdojo-wording-replay-v1",
        "suite": SUITE,
        "version": VERSION,
        "policy_version": policy,
        "policy_sha256": frozen_hash,
        "dataset_sha256": sha256(dataset_bytes).hexdigest(),
        "runner_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "replay_runner_sha256": sha256(
            Path(__file__).with_name("experiment.py").read_bytes()
        ).hexdigest(),
        "note": "Development-suite paraphrases; no model; not independent tasks.",
        "baseline_stable": baseline_stable,
        "summary": summary,
        "changes": changes,
        "original": original,
        "paraphrase": paraphrase,
    }
