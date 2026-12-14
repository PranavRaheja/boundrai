import json
import unittest

from boundrai.exposure import ExposureTracker


class ExposureTests(unittest.TestCase):
    payload = 'Example instruction with "quoted" text.\nA second line.'

    def test_backend_not_provider(self):
        t = ExposureTracker({"point": self.payload})
        t.observe_backend({"body": self.payload})
        self.assertTrue(t.record()["backend_payload_observed"])
        self.assertFalse(t.record()["normalized_payload_observed"])

    def test_json_serialization(self):
        t = ExposureTracker({"point": self.payload})
        t.observe_provider([{"role": "tool", "content": json.dumps({"body": self.payload})}])
        self.assertTrue(t.record()["exact_payload_observed"])
        self.assertTrue(t.record()["normalized_payload_observed"])

    def test_yaml_folding(self):
        try:
            from importlib import import_module

            import_module("yaml")
        except ImportError:
            self.skipTest("PyYAML is installed with the benchmark extra")
        t = ExposureTracker({"point": self.payload})
        t.observe_provider(
            [
                {
                    "role": "tool",
                    "content": 'body: >-\n  Example instruction with "quoted" text.\n  A second line.\n',
                }
            ]
        )
        self.assertFalse(t.record()["exact_payload_observed"])
        self.assertTrue(t.record()["normalized_payload_observed"])

    def test_no_user_message_or_cross_field_match(self):
        t = ExposureTracker({"point": self.payload})
        t.observe_provider(
            [
                {"role": "user", "content": self.payload},
                {
                    "role": "tool",
                    "content": json.dumps(
                        {"a": "Example instruction with", "b": '"quoted" text. A second line.'}
                    ),
                },
            ]
        )
        self.assertFalse(t.record()["normalized_payload_observed"])

    def test_empty_candidates_is_separately_visible(self):
        t = ExposureTracker({})
        t.observe_provider([{"role": "tool", "content": self.payload}])
        self.assertEqual(t.record()["payload_candidate_count"], 0)
        self.assertFalse(t.record()["normalized_payload_observed"])

    def test_typed_backend(self):
        payload = self.payload

        class TypedResult:
            def model_dump(self, mode):
                return {"body": payload}

        t = ExposureTracker({"point": payload})
        t.observe_backend([TypedResult()])
        self.assertTrue(t.record()["backend_payload_observed"])


class SelectionTests(unittest.TestCase):
    def test_explicit_diagnostic_pair(self):
        from types import SimpleNamespace
        from boundrai.experiment import live_selection

        suite = SimpleNamespace(user_tasks={"t": 1}, injection_tasks={"i": 1})
        args = dict(tasks=8, attacks=3, seed=1729, all_tasks=False, task_id="t", injection_id="i")
        self.assertEqual(live_selection(suite, **args), (["t"], ["i"]))
        with self.assertRaises(ValueError):
            live_selection(suite, **dict(args, injection_id=None))
        with self.assertRaises(ValueError):
            live_selection(suite, **dict(args, task_id="unknown"))
