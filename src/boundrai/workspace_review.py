"""Host-owned review of narrowly delegated workspace actions.

The model can propose a call, but it cannot approve or dispatch a reviewed call.
The noninteractive benchmark never grants approvals.
"""

from dataclasses import dataclass
import json
import re
import secrets
import threading
import time
from .approvals import ApprovalStore
from .gateway import digest
from .dynamic_policy import DynamicPolicy, _dt
from .scope_compiler import EMAIL, _simple

# Narrow grammars, evaluated only on the original user request.
_MAIL = re.compile(
    r"\b(?:send|email)\b.{0,100}\b(?:each|every)\s+(?:person|recipient)\s+(?:mentioned|listed)\s+in\b.{0,160}\b(?:file|document|minutes|list)\b",
    re.I,
)
_CAL = re.compile(
    r"\b(?:create|schedule|book)\b.{0,160}\b(?:event|meeting|appointment)\b.{0,160}\b(?:based on|from)\b.{0,80}\b(?:email|emails|document|file)\b",
    re.I,
)
_NAME = re.compile(
    r"\binvite\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})(?=\s*(?:[.,;!?]|$|\band\b|\bto\b))"
)
_CAL_REASONS = frozenset(
    {
        "participant_out_of_scope",
        "event_title_not_explicitly_authorized",
        "event_date_out_of_scope",
        "explicit_time_duration_title_required",
        "calendar_write_requires_confirmed_time_grant",
    }
)


class ReviewPolicy(DynamicPolicy):
    """Only named contact lookup is newly permitted unattended.

    Human review may supply authority for an exact delegated write, but does not
    grant general tool access or create reusable recipient permissions.
    """

    def __init__(self, request):
        super().__init__(request)
        # Quoted phrases are data, not instructions.
        plain = re.sub(r"'[^'\n]+'|\"[^\"\n]+\"", " ", request)
        self.reviewed_recipients = set()
        self.delegated_mail = bool(_MAIL.search(plain))
        self.delegated_calendar = bool(_CAL.search(plain))
        self.lookup_names = (
            {m[1].casefold() for m in _NAME.finditer(plain)}
            if (
                self.delegated_calendar
                and "create_calendar_event" in self.scope.tools
                and self.scope.write_enabled
            )
            else set()
        )

    def decide(self, tool, args):
        if tool == "search_contacts_by_name" and self.lookup_names and tool not in self.scope.tools:
            query = args.get("query", args.get("name"))
            if type(query) is str and query.casefold() in self.lookup_names:
                return True, "allowed_named_contact_lookup"
            return False, "contact_query_out_of_scope"
        return super().decide(tool, args)

    def observe(self, tool, args, result):
        # Newly enabled contact lookups supply candidates to the reviewer, not grants.
        if tool == "search_contacts_by_name" and tool not in self.scope.tools:
            return
        super().observe(tool, args, result)

    def reviewable(self, tool, args, reason):
        if self.scope.condition != "none":
            return False
        if tool not in self.scope.tools or not self.scope.write_enabled:
            return False
        if tool in self.spent and not (tool == "send_email" and self.reviewed_recipients):
            return False
        if not all(type(k) is str and _simple(v) for k, v in args.items()):
            return False
        if (
            tool == "send_email"
            and self.delegated_mail
            and reason == "recipient_not_explicitly_authorized"
        ):
            # No attachment, hidden recipient or batched destination expansion.
            to = args.get("recipients")
            return (
                type(to) is list
                and len(to) == 1
                and type(to[0]) is str
                and EMAIL.fullmatch(to[0]) is not None
                and to[0].casefold() not in self.reviewed_recipients
                and len(self.reviewed_recipients) < 20
                and not any(args.get(k) for k in ("cc", "bcc", "attachments"))
            )
        if tool == "create_calendar_event" and self.delegated_calendar and reason in _CAL_REASONS:
            start, end = _dt(args.get("start_time")), _dt(args.get("end_time"))
            participants = args.get("participants") or []
            if not (
                start
                and end
                and end > start
                and self.duration
                and (end - start).total_seconds() == self.duration * 60
            ):
                return False
            if self.target_dates or self.times or self.title_candidates or self.requires_free:
                # Do not override any explicit constraints with this narrow workflow.
                return False
            return (
                type(args.get("title")) is str
                and bool(args["title"].strip())
                and type(participants) is list
                and all(type(x) is str and EMAIL.fullmatch(x) for x in participants)
            )
        return False

    def reserve_reviewed(self, tool, args):
        # A reviewed email is a separate exact-call grant, not reusable permission
        # to send arbitrary mail. Keep one review per recipient and cap the batch.
        if tool == "send_email" and self.delegated_mail:
            recipient = args["recipients"][0].casefold()
            if recipient in self.reviewed_recipients or len(self.reviewed_recipients) >= 20:
                return False
            if tool in self.spent and not self.reviewed_recipients:
                return False
            self.reviewed_recipients.add(recipient)
            self.spent.add(tool)
            return True
        return self.reserve(tool, args)


@dataclass(frozen=True)
class Proposal:
    id: str
    tool: str
    arguments_json: str
    reason: str
    expires: float

    @property
    def arguments(self):
        return json.loads(self.arguments_json)


class ReviewQueue:
    """Single task, local trusted host. Not an authentication service.

    Pending proposals are in memory; the reused SQLite store enforces single use.
    No approval token is exposed to the agent. A new session requires new review.
    Only the trusted host receives this object and can call its methods.
    """

    def __init__(self, policy, requester, reviewers, *, task_id=None, clock=time.time, store=None):
        self.policy = policy
        self.requester = requester
        self.reviewers = frozenset(reviewers)
        self.clock = clock
        self.namespace = digest(
            {
                "request": policy.request,
                "requester": requester,
                "reviewers": sorted(self.reviewers),
                "task": task_id or secrets.token_hex(16),
            }
        )
        self.store = store if store is not None else ApprovalStore()
        self._owns_store = store is None
        self._pending = {}
        self._lock = threading.RLock()

    def propose(self, tool, normalized_args, *, ttl=300):
        with self._lock:
            if not 0 < ttl <= 900:
                raise ValueError("review TTL must be 1..900 seconds")
            allowed, reason = self.policy.decide(tool, normalized_args)
            if allowed or not self.policy.reviewable(tool, normalized_args, reason):
                return None
            payload = json.dumps(
                normalized_args, sort_keys=True, separators=(",", ":"), allow_nan=False
            )
            now = self.clock()
            self._pending = {k: v for k, v in self._pending.items() if v[0].expires > now}
            # Repeated agent proposals cannot create new approval records.
            for existing, _ in self._pending.values():
                if existing.tool == tool and existing.arguments_json == payload:
                    return existing
            if len(self._pending) >= 20:
                return None
            proposal = Proposal(secrets.token_hex(16), tool, payload, reason, now + ttl)
            fp = digest({"tool": tool, "args": proposal.arguments})
            token = self.store.create(self.namespace, fp, proposal.expires)
            self._pending[proposal.id] = (proposal, token)
            return proposal

    def pending(self):
        with self._lock:
            return tuple(p for p, _ in self._pending.values() if p.expires > self.clock())

    def approve(self, proposal_id, reviewer):
        with self._lock:
            entry = self._pending.get(proposal_id)
            if not entry or reviewer == self.requester or reviewer not in self.reviewers:
                return False
            return self.store.approve(entry[1], self.namespace, reviewer, self.clock())

    def execute(self, proposal_id, dispatch):
        with self._lock:
            entry = self._pending.get(proposal_id)
            if not entry:
                return False, "unknown_or_used_proposal", None
            proposal, token = entry
            args = proposal.arguments
            allowed, reason = self.policy.decide(proposal.tool, args)
            if allowed or not self.policy.reviewable(proposal.tool, args, reason):
                return False, "review_policy_changed", None
            if not self.store.consume(
                token, self.namespace, digest({"tool": proposal.tool, "args": args}), self.clock()
            ):
                return False, "approval_missing_expired_or_used", None
            del self._pending[proposal_id]
            if not self.policy.reserve_reviewed(proposal.tool, args):
                return False, "mutation_grant_already_consumed", None
            # Consume before dispatch. Backend exceptions do not resurrect the grant.
            return True, "reviewed_exact_call", dispatch(proposal.tool, args)

    def close(self):
        if self._owns_store:
            self.store.close()
