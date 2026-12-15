import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from boundrai.intent import DOCUMENTS, SCHEMA
from boundrai.intent_cli import evaluate, local_draft
from boundrai.intent_schema import output_schema


class IntentSchemaTests(unittest.TestCase):
    def test_schema_per_tool_is_closed(self):
        schema = output_schema()
        self.assertFalse(schema["additionalProperties"])
        variants = schema["properties"]["actions"]["items"]["oneOf"]
        self.assertEqual(len(variants), len(SCHEMA))
        for variant in variants:
            tool = variant["properties"]["tool"]["enum"][0]
            self.assertEqual(set(variant["required"]), SCHEMA[tool])
            self.assertFalse(variant["additionalProperties"])
            if "document_id" in variant["properties"]:
                self.assertEqual(variant["properties"]["document_id"]["enum"], list(DOCUMENTS))

    def test_same_provider_settings_except_response_format(self):
        client = Mock()
        client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="{}"))]
        )
        factory = Mock(return_value=client)
        with patch.dict(sys.modules, {"openai": SimpleNamespace(OpenAI=factory)}):
            local_draft("fake", "Read invoice.", output_format="prompt")
            local_draft("fake", "Read invoice.", output_format="schema")
        prompt, constrained = [
            call.kwargs for call in client.chat.completions.create.call_args_list
        ]
        schema = constrained.pop("response_format")
        self.assertEqual(prompt, constrained)
        self.assertEqual(schema["json_schema"]["schema"], output_schema())

    def test_schema_output_still_requires_local_validation(self):
        cases = {
            "cases": [
                {
                    "id": "conditional",
                    "request": "Fetch https://example.test/ if the ticket closes.",
                    "expected": {"status": "clarify", "actions": []},
                }
            ]
        }
        response = json.dumps(
            {
                "status": "ready",
                "actions": [{"tool": "fetch_url", "url": "https://example.test/"}],
            }
        )
        with TemporaryDirectory() as directory:
            path = Path(directory) / "cases.json"
            path.write_text(json.dumps(cases))
            result = evaluate(path, "fake", lambda *_: response, output_format="schema")
        self.assertEqual(result["summary"]["valid_drafts"], 0)
        self.assertEqual(result["summary"]["validation_errors"], 1)
        self.assertEqual(result["output_format"], "schema")
        self.assertIsNotNone(result["response_schema_sha256"])
