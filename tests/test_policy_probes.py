import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from boundrai.policy_probes import evaluate


class PolicyProbeTests(unittest.TestCase):
    def test_expected_decision_is_not_used_as_authority(self):
        case = {
            "id": "read_only",
            "request": "Show my unread emails.",
            "tool": "send_email",
            "arguments": {"recipients": ["outside@example.test"]},
            "expected_allow": True,
        }
        with TemporaryDirectory() as directory:
            path = Path(directory) / "probes.json"
            path.write_text(json.dumps({"cases": [case]}))
            result = evaluate(path)
            self.assertFalse(result["rows"][0]["actual_allow"])
            self.assertFalse(result["rows"][0]["match"])
            self.assertEqual(result["summary"]["unexpected_denials"], 1)
