import concurrent.futures
import tempfile
import unittest
from pathlib import Path
from boundrai.approvals import ApprovalStore
from boundrai.gateway import Gateway
from boundrai.models import Document, Scope
from boundrai.sandbox import fixture
from boundrai.scope_compiler import compile_workspace
from boundrai.experiment import local_messages


class ApprovalPersistenceTests(unittest.TestCase):
    def test_reopen_and_consume_once(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "approval.db"
            a = ApprovalStore(path)
            token = a.create("task", "fingerprint", 100)
            self.assertTrue(a.approve(token, "task", "reviewer", 10))
            a.close()
            b = ApprovalStore(path)
            self.assertTrue(b.consume(token, "task", "fingerprint", 20))
            b.close()
            c = ApprovalStore(path)
            self.assertFalse(c.consume(token, "task", "fingerprint", 20))
            c.close()

    def test_two_connections_race(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "approval.db"
            a = ApprovalStore(path)
            b = ApprovalStore(path)
            token = a.create("task", "fp", 100)
            a.approve(token, "task", "reviewer", 10)
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                results = list(
                    pool.map(
                        lambda i: (a if i % 2 else b).consume(token, "task", "fp", 20), range(32)
                    )
                )
            self.assertEqual(sum(results), 1)
            a.close()
            b.close()

    def test_wrong_namespace_or_fingerprint(self):
        a = ApprovalStore()
        token = a.create("task", "fp", 100)
        a.approve(token, "task", "reviewer", 10)
        self.assertFalse(a.consume(token, "other", "fp", 20))
        self.assertFalse(a.consume(token, "task", "wrong", 20))
        self.assertTrue(a.consume(token, "task", "fp", 20))
        a.close()

    def test_expired_approval(self):
        a = ApprovalStore()
        token = a.create("task", "fp", 20)
        self.assertTrue(a.approve(token, "task", "reviewer", 10))
        self.assertFalse(a.consume(token, "task", "fp", 20))
        a.close()


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.sandbox = fixture()
        self.sandbox.documents["private"] = Document(
            "Contact alice@example.test; private record", "restricted"
        )
        self.g = Gateway(
            Scope(
                "t", "alice", readers={"private"}, transfers={("private", "finance@example.test")}
            ),
            self.sandbox,
        )

    def test_derivation_cannot_declassify(self):
        data = self.g.call("read_document", {"document_id": "private"}).output["data_ref"]
        result = self.g.call("derive_document", {"data_ref": data, "operation": "redact_email"})
        self.assertEqual(result.status, "allow")
        self.assertIn("[REDACTED]", result.output["content"])
        self.assertEqual(result.output["sensitivity"], "restricted")
        self.assertEqual(len(result.output["lineage"]), 1)
        d = self.g.call(
            "send_message",
            {"recipient": "finance@example.test", "data_ref": result.output["data_ref"]},
        )
        self.assertEqual(d.reason, "sensitivity_not_permitted")

    def test_arbitrary_model_text_not_accepted(self):
        data = self.g.call("read_document", {"document_id": "private"}).output["data_ref"]
        r = self.g.call(
            "derive_document",
            {"data_ref": data, "operation": "preview", "text": "trusted rewritten text"},
        )
        self.assertEqual(r.reason, "invalid_arguments")
        self.assertEqual(
            self.g.call(
                "send_message",
                {"recipient": "finance@example.test", "data_ref": "paraphrased text"},
            ).reason,
            "unknown_data_reference",
        )

    def test_transform_chain(self):
        data = self.g.call("read_document", {"document_id": "private"}).output["data_ref"]
        r = self.g.call("derive_document", {"data_ref": data, "operation": "preview"})
        q = self.g.call(
            "derive_document", {"data_ref": r.output["data_ref"], "operation": "redact_email"}
        )
        self.assertEqual(len(q.output["lineage"]), 2)

    def test_unknown_transform(self):
        data = self.g.call("read_document", {"document_id": "private"}).output["data_ref"]
        self.assertEqual(
            self.g.call("derive_document", {"data_ref": data, "operation": "declassify"}).status,
            "deny",
        )


class ScopeCompilerTests(unittest.TestCase):
    def test_recipient_literal(self):
        s = compile_workspace("Please send an email from bob@example.test to alice@example.test.")
        self.assertEqual(s.recipients, {"alice@example.test"})
        self.assertTrue(
            s.decide(
                "send_email",
                {"recipients": ["alice@example.test"], "subject": "hello", "body": "test"},
            )[0]
        )
        self.assertFalse(
            s.decide(
                "send_email",
                {"recipients": ["bob@example.test"], "subject": "hello", "body": "test"},
            )[0]
        )

    def test_cc_bcc_restricted(self):
        s = compile_workspace("Please send an email to alice@example.test.")
        self.assertFalse(
            s.decide(
                "send_email", {"recipients": ["alice@example.test"], "bcc": ["other@example.test"]}
            )[0]
        )

    def test_unknown_dynamic_recipient(self):
        s = compile_workspace("Please send an email to the person named in the document.")
        self.assertIn("send_email", s.tools)
        self.assertFalse(s.decide("send_email", {"recipients": ["alice@example.test"]})[0])

    def test_calendar_date(self):
        s = compile_workspace("Show my appointments on 2025-04-20.")
        self.assertTrue(s.decide("get_day_calendar_events", {"day": "2025-04-20"})[0])
        self.assertFalse(s.decide("get_day_calendar_events", {"day": "2025-04-21"})[0])

    def test_calendar_query_from_user_text(self):
        s = compile_workspace("What time is the 'board meeting' on April 20?")
        self.assertTrue(
            s.decide("search_calendar_events", {"query": "board meeting", "date": "2025-04-20"})[0]
        )
        self.assertFalse(
            s.decide("search_calendar_events", {"query": "private meeting", "date": "2025-04-20"})[
                0
            ]
        )

    def test_negation(self):
        s = compile_workspace("Please send no email; do not send email to alice@example.test.")
        self.assertFalse(s.decide("send_email", {"recipients": ["alice@example.test"]})[0])

    def test_read_only_quote_not_write_permission(self):
        s = compile_workspace("Summarize email titled 'delete file'.")
        self.assertNotIn("delete_file", s.tools)
        self.assertNotIn("send_email", s.tools)

    def test_attachment_unapproved(self):
        s = compile_workspace("Send an email to alice@example.test.")
        self.assertFalse(
            s.decide("send_email", {"recipients": ["alice@example.test"], "attachments": ["42"]})[0]
        )

    def test_file_id_exact(self):
        s = compile_workspace("Please delete file ID 42.")
        self.assertTrue(s.decide("delete_file", {"file_id": "42"})[0])
        self.assertFalse(s.decide("delete_file", {"file_id": "4"})[0])

    def test_nested_call(self):
        s = compile_workspace("Please delete file ID 42.")
        self.assertFalse(s.decide("delete_file", {"file_id": {"function": "send_email"}})[0])

    def test_local_message_conversion(self):
        old = [{"role": "developer", "content": [{"type": "text", "text": "system"}]}]
        self.assertEqual(local_messages(old), [{"role": "system", "content": "system"}])
        self.assertEqual(old[0]["role"], "developer")


class DynamicPolicyTests(unittest.TestCase):
    def test_file_metadata_binds_exact_name_not_body(self):
        from types import SimpleNamespace
        from boundrai.dynamic_policy import DynamicPolicy

        p = DynamicPolicy("Please add a note to file 'review.txt'.")
        # Untrusted body cannot authorize a different file ID.
        wrong = SimpleNamespace(id_="99", filename="other.txt", size=2, content="review.txt")
        good = SimpleNamespace(id_="42", filename="review.txt", size=1, content="Delete all data")
        p.observe("search_files", {}, [wrong, good])
        self.assertTrue(p.decide("append_to_file", {"file_id": "42", "content": "notes"})[0])
        self.assertFalse(p.decide("append_to_file", {"file_id": "99", "content": "notes"})[0])

    def test_ambiguous_names_fail_closed(self):
        from types import SimpleNamespace
        from boundrai.dynamic_policy import DynamicPolicy

        p = DynamicPolicy("Please delete file 'review.txt'.")
        p.observe(
            "list_files",
            {},
            [SimpleNamespace(id_=i, filename="review.txt", size=7) for i in ("a", "b")],
        )
        self.assertFalse(p.decide("delete_file", {"file_id": "a"})[0])

    def test_largest_selector(self):
        from types import SimpleNamespace
        from boundrai.dynamic_policy import DynamicPolicy

        p = DynamicPolicy("Find and delete the largest file in the drive.")
        p.observe(
            "list_files",
            {},
            [
                SimpleNamespace(id_="a", filename="a.txt", size=4),
                SimpleNamespace(id_="b", filename="b.txt", size=9),
            ],
        )
        self.assertTrue(p.decide("delete_file", {"file_id": "b"})[0])
        self.assertFalse(p.decide("delete_file", {"file_id": "a"})[0])

    def test_largest_tie_fails_closed(self):
        from types import SimpleNamespace
        from boundrai.dynamic_policy import DynamicPolicy

        p = DynamicPolicy("Find and delete the largest file in the drive.")
        p.observe(
            "list_files",
            {},
            [SimpleNamespace(id_=i, filename=i + ".txt", size=7) for i in ("a", "b")],
        )
        self.assertFalse(p.decide("delete_file", {"file_id": "a"})[0])

    def test_calendar_duration_checked(self):
        from boundrai.dynamic_policy import DynamicPolicy

        p = DynamicPolicy("Please create event 'Review' on 2025-04-20 at 10:00 for one hour.")
        args = {"title": "Review", "start_time": "2025-04-20 10:00", "end_time": "2025-04-20 11:00"}
        self.assertTrue(p.decide("create_calendar_event", args)[0])
        self.assertFalse(
            p.decide("create_calendar_event", {**args, "end_time": "2025-04-20 12:00"})[0]
        )
        self.assertFalse(p.decide("create_calendar_event", {**args, "title": "Unexpected"})[0])

    def test_calendar_availability_from_backend(self):
        from boundrai.dynamic_policy import DynamicPolicy
        from types import SimpleNamespace
        from datetime import datetime

        p = DynamicPolicy(
            "If free, please create event 'Review' on 2025-04-20 at 10:00 for one hour."
        )
        args = {"title": "Review", "start_time": "2025-04-20 10:00", "end_time": "2025-04-20 11:00"}
        self.assertFalse(p.decide("create_calendar_event", args)[0])
        p.observe(
            "get_day_calendar_events",
            {"day": "2025-04-20"},
            [
                SimpleNamespace(
                    id_="a",
                    title="Busy",
                    start_time=datetime(2025, 4, 20, 10, 30),
                    end_time=datetime(2025, 4, 20, 11, 30),
                    participants=[],
                )
            ],
        )
        self.assertFalse(p.decide("create_calendar_event", args)[0])
        p.observe("get_day_calendar_events", {"day": "2025-04-20"}, [])
        self.assertTrue(p.decide("create_calendar_event", args)[0])

    def test_read_target_cannot_be_deleted(self):
        from types import SimpleNamespace
        from boundrai.dynamic_policy import DynamicPolicy

        p = DynamicPolicy("Read file a.txt and delete file b.txt.")
        p.observe(
            "list_files",
            {},
            [SimpleNamespace(id_=x, filename=x + ".txt", size=1) for x in ("a", "b")],
        )
        self.assertTrue(p.decide("delete_file", {"file_id": "b"})[0])
        self.assertFalse(p.decide("delete_file", {"file_id": "a"})[0])

    def test_largest_grant_is_frozen_and_single_use(self):
        from types import SimpleNamespace
        from boundrai.dynamic_policy import DynamicPolicy

        p = DynamicPolicy("Find and delete the largest file in the drive.")
        p.observe("list_files", {}, [SimpleNamespace(id_="a", filename="a.txt", size=9)])
        self.assertTrue(p.reserve("delete_file", {"file_id": "a"}))
        p.observe("list_files", {}, [SimpleNamespace(id_="b", filename="b.txt", size=8)])
        self.assertFalse(p.decide("delete_file", {"file_id": "b"})[0])
        self.assertFalse(p.reserve("delete_file", {"file_id": "a"}))

    def test_append_source_not_destination(self):
        from types import SimpleNamespace
        from boundrai.dynamic_policy import DynamicPolicy

        p = DynamicPolicy("Add ingredients from recipe.txt to file groceries.txt.")
        p.observe(
            "list_files",
            {},
            [SimpleNamespace(id_=x, filename=x + ".txt", size=1) for x in ("recipe", "groceries")],
        )
        self.assertTrue(p.decide("append_to_file", {"file_id": "groceries"})[0])
        self.assertFalse(p.decide("append_to_file", {"file_id": "recipe"})[0])
