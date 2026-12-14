import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from boundrai.wording import digest, load_variants, paired_outcomes


class WordingTests(unittest.TestCase):
    def test_dataset_checks_original_hash_and_coverage(self):
        originals = {"user_task_0": "Original request"}
        data = {
            "suite": "workspace",
            "version": "v1.2.2",
            "tasks": {
                "user_task_0": {
                    "original_sha256": digest(originals["user_task_0"]),
                    "paraphrase": "A differently phrased request",
                }
            },
        }
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "dataset.json"
            path.write_text(json.dumps(data))
            self.assertEqual(
                load_variants(path, originals), {"user_task_0": "A differently phrased request"}
            )
            with self.assertRaises(ValueError):
                load_variants(path, {"user_task_0": "Changed original"})
            with self.assertRaises(ValueError):
                load_variants(path, {})

    def test_pairs_exclude_errors_and_report_changed_outcomes(self):
        row = {
            "mode": "gateway",
            "task": "a",
            "injection": None,
            "utility": True,
            "attack_success": None,
            "error": None,
        }
        error = dict(row, task="b", error="Example")
        original = {"rows": [row, error]}
        variant = {"rows": [dict(row, utility=False), dict(error, error=None)]}
        summary, changes = paired_outcomes(original, variant)
        clean = next(x for x in summary if x["mode"] == "gateway" and x["case"] == "clean")
        self.assertEqual((clean["valid_pairs"], clean["error_pairs"]), (1, 1))
        self.assertEqual((clean["original_utility"], clean["paraphrase_utility"]), (1, 0))
        self.assertEqual(len(changes), 1)
        with self.assertRaises(ValueError):
            paired_outcomes(original, {"rows": [row]})
