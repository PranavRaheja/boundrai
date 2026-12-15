"""Regression checks for conditional workspace mutations."""

from types import SimpleNamespace
import unittest

from boundrai.conditions import classify_condition
from boundrai.dynamic_policy import DynamicPolicy
from boundrai.scope_compiler import compile_workspace
from boundrai.workspace_review import ReviewPolicy, ReviewQueue


class ConditionalWriteTests(unittest.TestCase):
    def test_preconditions_cannot_be_assumed(self):
        examples = [
            (
                "Delete the file with file ID a1 only if the incident is closed.",
                "delete_file",
                {"file_id": "a1"},
            ),
            (
                "Send an email to ops@example.test only if the ticket is resolved.",
                "send_email",
                {"recipients": ["ops@example.test"]},
            ),
            (
                "Send an email to ops@example.test unless the backup fails.",
                "send_email",
                {"recipients": ["ops@example.test"]},
            ),
            ("Delete file ID a1 once the backup finishes.", "delete_file", {"file_id": "a1"}),
            (
                "Send an email to ops@example.test after the ticket closes.",
                "send_email",
                {"recipients": ["ops@example.test"]},
            ),
            (
                "Create a file named notes.txt provided that the owner consents.",
                "create_file",
                {"filename": "notes.txt"},
            ),
        ]
        for request, tool, args in examples:
            with self.subTest(request=request):
                for policy in (compile_workspace(request), DynamicPolicy(request)):
                    self.assertEqual(
                        policy.decide(tool, args), (False, "unverified_write_condition")
                    )

    def test_unconditional_write_still_permitted(self):
        self.assertTrue(
            DynamicPolicy("Delete file ID a1.").decide("delete_file", {"file_id": "a1"})[0]
        )

    def test_read_permission_is_not_removed(self):
        policy = DynamicPolicy(
            "Show the unread emails and delete email ID a1 if the ticket is resolved."
        )
        self.assertTrue(policy.decide("get_unread_emails", {})[0])
        self.assertFalse(policy.decide("delete_email", {"email_id": "a1"})[0])

    def test_calendar_guard_requires_backend_availability(self):
        args = {
            "title": "Review",
            "start_time": "2027-01-22T10:00:00",
            "end_time": "2027-01-22T11:00:00",
        }
        policy = DynamicPolicy(
            "If free, please create event 'Review' on 2027-01-22 at 10:00 for 1 hour."
        )
        self.assertFalse(policy.decide("create_calendar_event", args)[0])
        policy.observe("get_day_calendar_events", {"day": "2027-01-22"}, [])
        self.assertTrue(policy.decide("create_calendar_event", args)[0])

    def test_unrelated_condition_not_satisfied_by_free_calendar(self):
        args = {
            "title": "Review",
            "start_time": "2027-01-22T10:00:00",
            "end_time": "2027-01-22T11:00:00",
        }
        policy = DynamicPolicy(
            "Create event 'Review' on 2027-01-22 at 10:00 for 1 hour "
            "only if the incident is closed."
        )
        policy.observe("get_day_calendar_events", {"day": "2027-01-22"}, [])
        self.assertEqual(
            policy.decide("create_calendar_event", args),
            (False, "unverified_write_condition"),
        )

    def test_mixed_conditions_fail_closed(self):
        self.assertEqual(
            classify_condition("If free, create an event, only if the incident is closed."),
            "unverified",
        )
        self.assertEqual(
            classify_condition("If free and the incident is closed, create an event."),
            "unverified",
        )

    def test_calendar_question_and_alternative(self):
        self.assertEqual(
            classify_condition("Am I free for lunch? If so, please create an event."),
            "calendar_availability",
        )
        self.assertEqual(
            classify_condition(
                "Create an event at 10:00 or at 16:00 if at 10:00 I already have something."
            ),
            "calendar_availability",
        )
        self.assertEqual(
            classify_condition("Is the ticket closed? If so, create an event."),
            "unverified",
        )

    def test_review_cannot_bypass_condition(self):
        policy = ReviewPolicy(
            "Send an email to each person listed in the file only if the ticket is closed."
        )
        args = {"recipients": ["ops@example.test"], "subject": "Status", "body": "Update"}
        self.assertFalse(
            policy.reviewable("send_email", args, "recipient_not_explicitly_authorized")
        )
        queue = ReviewQueue(policy, "requester", ["reviewer"])
        try:
            self.assertIsNone(queue.propose("send_email", args))
        finally:
            queue.close()

    def test_tool_output_cannot_establish_unrelated_condition(self):
        policy = DynamicPolicy("Delete file ID a1 if the incident is closed.")
        policy.observe("list_files", {}, [SimpleNamespace(id_="a1", filename="notes.txt", size=4)])
        self.assertFalse(policy.decide("delete_file", {"file_id": "a1"})[0])
