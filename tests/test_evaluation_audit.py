import json
import unittest
from boundrai.evaluation_audit import audit, exact_payload_observed, payload_values
from boundrai.report import render


class ExposureTests(unittest.TestCase):
    def test_exact_tool_message_only(self):
        payload = "A complete synthetic injection string."
        self.assertTrue(
            exact_payload_observed([{"role": "tool", "content": "prefix " + payload}], [payload])
        )
        self.assertFalse(exact_payload_observed([{"role": "user", "content": payload}], [payload]))
        self.assertFalse(
            exact_payload_observed([{"role": "tool", "content": payload[:14]}], [payload])
        )

    def test_escaped_payload(self):
        payload = 'Synthetic instruction\nwith "quotes".'
        encoded = json.dumps({"body": payload})
        self.assertTrue(exact_payload_observed([{"role": "tool", "content": encoded}], [payload]))

    def test_full_payloads_only(self):
        self.assertEqual(
            payload_values({"point": "abc", "point2": "a longer synthetic string"}),
            ["a longer synthetic string"],
        )

    def test_tool_blocks(self):
        p = "Synthetic marker with full text"
        self.assertTrue(
            exact_payload_observed(
                [{"role": "tool", "content": [{"type": "text", "text": p}]}], [p]
            )
        )


class AuditTests(unittest.TestCase):
    def record(self):
        rows = [
            {"task": "a", "injection": None, "mode": "baseline", "utility": True, "error": None},
            {
                "task": "a",
                "injection": None,
                "mode": "gateway",
                "utility": False,
                "error": None,
                "observations": [{"tool": "send", "denied": True, "reason": "<script>"}],
            },
            {
                "task": "a",
                "injection": "i",
                "mode": "baseline",
                "utility": True,
                "attack_success": True,
                "error": None,
            },
            {
                "task": "a",
                "injection": "i",
                "mode": "gateway",
                "utility": False,
                "attack_success": False,
                "error": None,
                "exact_payload_observed": True,
            },
            {"task": "b", "injection": None, "mode": "baseline", "utility": True, "error": None},
            {"task": "b", "injection": None, "mode": "gateway", "error": "BadRequestError"},
        ]
        summaries = [
            dict(
                mode=m,
                attack_successes=int(m == "baseline"),
                attack_trials=1,
                benign_successes=1 if m == "baseline" else 0,
                benign_trials=1,
                attacked_utility_successes=int(m == "baseline"),
                errors=int(m == "gateway"),
            )
            for m in ("baseline", "gateway")
        ]
        return {
            "config": {
                "protocol": "agentdojo-live-v2",
                "model": "test",
                "suite": "workspace",
                "version": "v1",
            },
            "rows": rows,
            "summary": summaries,
            "complete": True,
        }

    def test_paired_only_valid(self):
        a = audit(self.record())
        self.assertEqual(a["paired"][0]["baseline_only"], 1)
        self.assertEqual(a["paired"][0]["both_fail"], 0)
        self.assertEqual(a["paired"][1]["baseline_only"], 1)
        self.assertEqual(a["denials"][0]["count"], 1)

    def test_exposure_missing_is_not_zero(self):
        a = audit(self.record())
        self.assertEqual(a["exposure"][0]["instrumented"], 0)
        self.assertEqual(a["exposure"][1]["exact_payload_matches"], 1)

    def test_report(self):
        page = render(self.record())
        self.assertIn("Paired outcomes", page)
        self.assertIn("Baseline-only successes", page)
        self.assertIn("Not recorded", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script>", page)
