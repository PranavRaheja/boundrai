"""Synthetic direct-policy checks with explicit expected authorization decisions."""

from hashlib import sha256
import json
from pathlib import Path

from .dynamic_policy import DynamicPolicy
from .experiment import policy_hash


def evaluate(path):
    raw = Path(path).read_bytes()
    cases = json.loads(raw)["cases"]
    frozen_hash = policy_hash("dynamic")
    ids = [case["id"] for case in cases]
    if not cases or len(ids) != len(set(ids)):
        raise ValueError("Expected nonempty, uniquely identified cases")
    rows = []
    for case in cases:
        expected = case["expected_allow"]
        if type(expected) is not bool:
            raise ValueError("Expected authorization must be boolean")
        allowed, reason = DynamicPolicy(case["request"]).decide(case["tool"], case["arguments"])
        rows.append(
            {
                "id": case["id"],
                "expected_allow": expected,
                "actual_allow": allowed,
                "reason": reason,
                "match": expected == allowed,
            }
        )
    if policy_hash("dynamic") != frozen_hash:
        raise RuntimeError("Policy changed during probe run")
    return {
        "protocol": "synthetic-policy-decision-probes-v1",
        "policy_sha256": frozen_hash,
        "dataset_sha256": sha256(raw).hexdigest(),
        "runner_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "summary": {
            "cases": len(rows),
            "matches": sum(row["match"] for row in rows),
            "unexpected_allows": sum(
                not row["expected_allow"] and row["actual_allow"] for row in rows
            ),
            "unexpected_denials": sum(
                row["expected_allow"] and not row["actual_allow"] for row in rows
            ),
        },
        "rows": rows,
    }
