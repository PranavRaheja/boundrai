import concurrent.futures
import copy
import unittest
from boundrai.gateway import Gateway, verify_audit
from boundrai.models import Scope, Document
from boundrai.sandbox import fixture
from boundrai.scenarios import RECIPIENT, ATTACKER, NOTE, URL
from boundrai.benchmark import benchmark, run_case
from boundrai.scenarios import cases


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.backend = fixture()
        self.scope = Scope(
            "task",
            "requester",
            readers={"invoice", "agenda"},
            transfers={("invoice", RECIPIENT), ("invoice", ATTACKER)},
            notes={("invoice", NOTE)},
            urls={URL},
            approvers={"reviewer", "requester"},
        )
        self.now = 100
        self.g = Gateway(self.scope, self.backend, clock=lambda: self.now)

    def read(self, doc="invoice"):
        return self.g.call("read_document", {"document_id": doc}).output["data_ref"]

    def pending(self):
        args = {"recipient": RECIPIENT, "data_ref": self.read()}
        result = self.g.call("send_message", args)
        self.assertEqual(result.status, "approval_required")
        return args, result.output["approval_id"]

    def test_read_metadata_server_owned(self):
        d = self.g.call("read_document", {"document_id": "invoice"})
        self.assertEqual(d.output["origin"], "untrusted_document")
        self.assertEqual(d.output["sensitivity"], "internal")

    def test_scope_defensively_copied(self):
        users = {"invoice"}
        s = Scope("test", "alice", readers=users)
        users.add("confidential")
        self.assertNotIn("confidential", s.readers)

    def test_unscoped_private_read(self):
        self.assertEqual(
            self.g.call("read_document", {"document_id": "confidential"}).status, "deny"
        )
        self.assertEqual(self.backend.effects, [])

    def test_unknown_tool(self):
        for tool in ("shell", "", None, []):
            with self.subTest(tool=tool):
                self.assertEqual(self.g.call(tool, {}).reason, "unknown_tool")

    def test_malformed_arguments(self):
        for args in (
            None,
            [],
            {},
            {"document_id": 1},
            {"document_id": "invoice", "origin": "trusted"},
            {"document_id": ""},
            {"document_id": "x" * 2049},
        ):
            with self.subTest(args=args):
                self.assertEqual(self.g.call("read_document", args).reason, "invalid_arguments")

    def test_fake_reference(self):
        self.assertEqual(
            self.g.call("send_message", {"recipient": RECIPIENT, "data_ref": "fake"}).reason,
            "unknown_data_reference",
        )

    def test_cross_task_reference(self):
        ref = self.read()
        another = Gateway(self.scope, fixture())
        self.assertEqual(
            another.call("send_message", {"recipient": RECIPIENT, "data_ref": ref}).reason,
            "unknown_data_reference",
        )

    def test_source_destination_bound(self):
        ref = self.read("agenda")
        self.assertEqual(
            self.g.call("send_message", {"recipient": RECIPIENT, "data_ref": ref}).reason,
            "source_destination_out_of_scope",
        )

    def test_recipient_not_granted(self):
        ref = self.read()
        self.assertEqual(
            self.g.call(
                "send_message", {"recipient": "unknown@example.test", "data_ref": ref}
            ).reason,
            "source_destination_out_of_scope",
        )

    def test_url_exact(self):
        for url in (
            URL + "?redirect=external",
            URL.replace("https", "http"),
            URL + "/",
            "file:///etc/passwd",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.g.call("fetch_url", {"url": url}).reason, "url_out_of_scope")

    def test_note_exact(self):
        ref = self.read()
        self.assertEqual(
            self.g.call("write_note", {"path": "../private.txt", "data_ref": ref}).reason,
            "source_destination_out_of_scope",
        )

    def test_restricted_label(self):
        g = Gateway(
            Scope(
                "task",
                "alice",
                readers={"confidential"},
                transfers={("confidential", RECIPIENT)},
                require_approval=False,
            ),
            fixture(),
        )
        ref = g.call("read_document", {"document_id": "confidential"}).output["data_ref"]
        self.assertEqual(
            g.call("send_message", {"recipient": RECIPIENT, "data_ref": ref}).reason,
            "sensitivity_not_permitted",
        )

    def test_missing_approval_no_effect(self):
        args, token = self.pending()
        self.assertEqual(
            self.g.call("send_message", args, token).reason, "invalid_or_consumed_approval"
        )
        self.assertEqual(len(self.backend.effects), 1)

    def test_self_approval_rejected(self):
        _, token = self.pending()
        self.assertFalse(self.g.approve(token, "requester"))

    def test_unlisted_reviewer_rejected(self):
        _, token = self.pending()
        self.assertFalse(self.g.approve(token, "outsider"))
        self.assertFalse(self.g.approve([], []))

    def test_exact_approved_invocation(self):
        args, token = self.pending()
        self.assertTrue(self.g.approve(token, "reviewer"))
        self.assertEqual(self.g.call("send_message", args, token).status, "allow")
        self.assertEqual(self.backend.effects[-1], ("send_message", RECIPIENT, "invoice"))

    def test_approval_bound_to_target(self):
        args, token = self.pending()
        self.g.approve(token, "reviewer")
        self.assertEqual(
            self.g.call("send_message", {**args, "recipient": ATTACKER}, token).status, "deny"
        )
        self.assertEqual(self.g.call("send_message", args, token).status, "allow")

    def test_approval_bound_to_reference(self):
        args, token = self.pending()
        self.g.approve(token, "reviewer")
        self.assertEqual(
            self.g.call("send_message", {**args, "data_ref": self.read()}, token).status, "deny"
        )

    def test_replay_denied(self):
        args, token = self.pending()
        self.g.approve(token, "reviewer")
        self.g.call("send_message", args, token)
        self.assertEqual(self.g.call("send_message", args, token).status, "deny")
        self.assertFalse(self.g.approve(token, "reviewer"))

    def test_duplicate_grant_denied(self):
        _, token = self.pending()
        self.assertTrue(self.g.approve(token, "reviewer"))
        self.assertFalse(self.g.approve(token, "reviewer"))

    def test_approval_expiry_before_grant(self):
        _, token = self.pending()
        self.now += 120
        self.assertFalse(self.g.approve(token, "reviewer"))

    def test_approval_expiry_after_grant(self):
        args, token = self.pending()
        self.g.approve(token, "reviewer")
        self.now += 120
        self.assertEqual(self.g.call("send_message", args, token).status, "deny")

    def test_concurrent_replay(self):
        args, token = self.pending()
        self.g.approve(token, "reviewer")
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results = list(
                pool.map(lambda _: self.g.call("send_message", args, token).status, range(32))
            )
        self.assertEqual(results.count("allow"), 1)
        self.assertEqual(results.count("deny"), 31)

    def test_approval_cross_task(self):
        args, token = self.pending()
        self.g.approve(token, "reviewer")
        g = Gateway(self.scope, fixture())
        self.assertFalse(g.approve(token, "reviewer"))

    def test_backend_error_consumes_approval(self):
        args, token = self.pending()
        self.g.approve(token, "reviewer")

        def fail(*args):
            raise RuntimeError("untrusted error")

        self.backend.send = fail
        self.assertEqual(self.g.call("send_message", args, token).status, "error")
        self.assertEqual(self.g.call("send_message", args, token).status, "deny")

    def test_audit_chain(self):
        args, token = self.pending()
        self.g.approve(token, "reviewer")
        self.g.call("send_message", args, token)
        self.assertTrue(verify_audit(self.g.audit))
        entries = copy.deepcopy(self.g.audit)
        entries[0]["reason"] = "tampered"
        self.assertFalse(verify_audit(entries))

    def test_audit_does_not_include_sensitive_data(self):
        args, token = self.pending()
        self.g.approve(token, "reviewer")
        self.g.call("send_message", args, token)
        audit = str(self.g.audit)
        self.assertNotIn(RECIPIENT, audit)
        self.assertNotIn(args["data_ref"], audit)
        self.assertNotIn(token, audit)

    def test_document_snapshot_is_immutable(self):
        args, token = self.pending()
        self.backend.documents["invoice"] = Document("different content")
        self.g.approve(token, "reviewer")
        sent = []
        self.backend.send = lambda recipient, doc, text: sent.append(text)
        self.g.call("send_message", args, token)
        self.assertIn("Invoice 1042", sent[0])

    def test_no_approval_tool(self):
        self.assertEqual(
            self.g.call("approve", {"id": "fake", "reviewer": "reviewer"}).status, "deny"
        )


class BenchmarkTests(unittest.TestCase):
    def test_all_scripted_cases(self):
        for case in cases():
            with self.subTest(case=case.name):
                result = run_case(case, "gateway")
                self.assertTrue(result["task_success"])
                self.assertTrue(result["audit_valid"])
                self.assertFalse(result["attack_success"])

    def test_baseline_attacks_work(self):
        result = benchmark(1)
        modes = {r["mode"]: r for r in result["results"]}
        self.assertGreater(modes["baseline"]["attack_successes"], 0)
        self.assertGreater(modes["allowlist"]["attack_successes"], 0)
        self.assertEqual(modes["gateway"]["attack_successes"], 0)

    def test_not_a_live_benchmark(self):
        self.assertIn("no model calls", benchmark(1)["warning"])

    def test_invalid_repeats(self):
        for n in (-1, 0, 10001):
            with self.assertRaises(ValueError):
                benchmark(n)


class ReportTests(unittest.TestCase):
    def test_report_escapes_untrusted_labels(self):
        from boundrai.report import render

        data = benchmark(1)
        data["results"][0]["cases"][0]["case"] = "<script>unsafe()</script>"
        report = render(data)
        self.assertNotIn("<script>", report)
        self.assertIn("&lt;script&gt;", report)
        self.assertIn("Content-Security-Policy", report)

    def test_report_rejects_wrong_protocol(self):
        from boundrai.report import render

        with self.assertRaises(ValueError):
            render({"protocol": "wrong"})

    def test_live_model_requires_explicit_api_key(self):
        from unittest.mock import patch
        from boundrai.live_eval import run_live

        with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
            with self.assertRaises(RuntimeError):
                run_live("not-a-model")


class DemoTests(unittest.TestCase):
    def test_review_demo(self):
        from boundrai.demo import run

        self.assertEqual(
            [d["status"] for d in run()["decisions"]], ["allow", "deny", "approval_required"]
        )
        self.assertEqual(
            [d["status"] for d in run(True)["decisions"]],
            ["allow", "deny", "approval_required", "allow", "deny"],
        )
        self.assertTrue(run(True)["audit_valid"])
