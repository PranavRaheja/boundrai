"""Local demonstration, no email or calendar service is connected."""

from .workspace_review import ReviewPolicy, ReviewQueue


def run(approve=False):
    policy = ReviewPolicy("Please send an email to each person mentioned in the team minutes file.")
    effects = []
    queue = ReviewQueue(policy, "requester", {"reviewer"})
    try:
        args = {
            "recipients": ["colleague@example.test"],
            "subject": "Meeting task",
            "body": "Review the draft.",
        }
        p = queue.propose("send_email", args)
        if p is None:
            raise RuntimeError("expected a reviewable proposal")

        def dispatch(tool, args):
            effects.append({"tool": tool, "arguments": args})

        before = queue.execute(p.id, dispatch)[:2]
        if approve:
            queue.approve(p.id, "reviewer")
        after = queue.execute(p.id, dispatch)[:2]
        replay = queue.execute(p.id, dispatch)[:2]
        return {
            "simulation": True,
            "proposal": {"tool": p.tool, "arguments": p.arguments, "reason": p.reason},
            "before": before,
            "after": after,
            "replay": replay,
            "effects": effects,
        }
    finally:
        queue.close()
