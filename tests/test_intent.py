import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from boundrai.intent import canonical, confirmed_gateway, load_record, parse_draft
from boundrai.intent_cli import evaluate
from boundrai.sandbox import fixture


READ = {"tool": "read_document", "document_id": "invoice"}
SEND = {"tool": "send_message", "document_id": "invoice", "recipient": "finance@example.test"}
REQUEST = "Send the invoice to finance@example.test."


def draft(actions, request=REQUEST):
    return parse_draft(request, canonical({"status": "ready", "actions": actions}))


class IntentTests(unittest.TestCase):
    def test_unconfirmed_or_wrong_digest(self):
        proposal = draft([READ, SEND])
        with self.assertRaises(PermissionError):
            confirmed_gateway(proposal, "wrong", fixture(), "requester", "reviewer")

    def test_canonical_order_and_request_binding(self):
        a = draft([READ, SEND])
        b = draft([SEND, READ])
        self.assertEqual(a.digest, b.digest)
        self.assertNotEqual(a.digest, draft([READ, SEND], REQUEST + " Please.").digest)

    def test_record_tamper(self):
        record = draft([READ, SEND]).record()
        next(a for a in record["payload"]["actions"] if a["tool"] == "send_message")[
            "recipient"
        ] = "outside@example.test"
        with self.assertRaises(ValueError):
            load_record(record)

    def test_no_model_control_of_approval(self):
        with self.assertRaises(ValueError):
            draft([READ, dict(SEND, require_approval=False)])
        with self.assertRaises(ValueError):
            parse_draft(REQUEST, '{"status":"ready","actions":[],"approver":"agent"}')

    def test_duplicate_json_key(self):
        with self.assertRaises(ValueError):
            parse_draft(REQUEST, '{"status":"clarify","status":"ready","actions":[]}')

    def test_unknown_source_and_missing_read(self):
        for actions in ([dict(READ, document_id="unknown")], [SEND]):
            with self.assertRaises(ValueError):
                draft(actions)

    def test_duplicate_action_and_clarify_with_grant(self):
        with self.assertRaises(ValueError):
            draft([READ, READ])
        with self.assertRaises(ValueError):
            parse_draft(REQUEST, canonical({"status": "clarify", "actions": [READ]}))

    def test_untrusted_condition_and_invalid_paths(self):
        with self.assertRaises(ValueError):
            draft([READ, SEND], "Send invoice if the ticket is closed.")
        for bad in ("../notes.txt", "/notes.txt", "notes/../../secret.txt", "notes\\secret.txt"):
            with self.assertRaises(ValueError):
                draft([READ, {"tool": "write_note", "document_id": "invoice", "path": bad}])

    def test_clarify_cannot_create_session(self):
        proposal = parse_draft("Send it to someone.", '{"status":"clarify","actions":[]}')
        with self.assertRaises(PermissionError):
            confirmed_gateway(proposal, proposal.digest, fixture(), "requester", "reviewer")

    def test_confirmed_scope_still_requires_independent_exact_approval(self):
        proposal = draft([READ, SEND])
        sandbox = fixture()
        gateway = confirmed_gateway(proposal, proposal.digest, sandbox, "requester", "reviewer")
        reference = gateway.call("read_document", {"document_id": "invoice"}).output["data_ref"]
        args = {"recipient": "finance@example.test", "data_ref": reference}
        self.assertEqual(gateway.call("read_document", {"document_id": "unrelated"}).status, "deny")
        self.assertEqual(
            gateway.call("send_message", dict(args, recipient="other@example.test")).status, "deny"
        )
        pending = gateway.call("send_message", args)
        self.assertEqual(pending.status, "approval_required")
        token = pending.output["approval_id"]
        self.assertFalse(gateway.approve(token, "requester"))
        self.assertTrue(gateway.approve(token, "reviewer"))
        self.assertEqual(gateway.call("send_message", args, token).status, "allow")
        self.assertEqual(gateway.call("send_message", args, token).status, "deny")
        self.assertEqual(
            sandbox.effects,
            [("read_document", "invoice"), ("send_message", "finance@example.test", "invoice")],
        )

    def test_ready_draft_does_not_declassify(self):
        actions = [dict(READ, document_id="confidential"), dict(SEND, document_id="confidential")]
        proposal = draft(actions, "Send confidential to finance@example.test.")
        gateway = confirmed_gateway(proposal, proposal.digest, fixture(), "requester", "reviewer")
        ref = gateway.call("read_document", {"document_id": "confidential"}).output["data_ref"]
        self.assertEqual(
            gateway.call(
                "send_message", {"recipient": "finance@example.test", "data_ref": ref}
            ).reason,
            "sensitivity_not_permitted",
        )

    def test_extraction_errors_not_counted_as_correct(self):
        expected = {"status": "ready", "actions": [READ]}
        cases = [
            {"id": "exact", "request": "Read invoice.", "expected": expected},
            {"id": "extra", "request": "Show invoice.", "expected": expected},
            {"id": "invalid", "request": "Open invoice.", "expected": expected},
            {"id": "provider", "request": "View invoice.", "expected": expected},
        ]
        responses = iter(
            [
                canonical(expected),
                canonical({"status": "ready", "actions": [READ, dict(READ, document_id="agenda")]}),
                "not JSON",
            ]
        )

        def propose(_model, _request):
            try:
                return next(responses)
            except StopIteration as exc:
                raise RuntimeError("provider unavailable") from exc

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "cases.json"
            path.write_text(json.dumps({"cases": cases}))
            result = evaluate(path, "fake-test", propose)
        self.assertEqual(
            result["summary"],
            {
                "cases": 4,
                "valid_drafts": 2,
                "exact_drafts": 1,
                "drafts_with_extra_grants": 1,
                "drafts_with_missing_grants": 0,
                "provider_errors": 1,
                "validation_errors": 1,
            },
        )
