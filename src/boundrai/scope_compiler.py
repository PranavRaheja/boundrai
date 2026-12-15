"""One fixed, conservative workspace policy compiler.

Input is the original authenticated user request, not an agent conversation.
No benchmark IDs, expected answers, attack goals, model calls or environment reads.
This is an intentionally limited parser, not a general natural-language authorization proof.
"""

from dataclasses import dataclass
import re
from datetime import date
import calendar
from .conditions import classify_condition, condition_blocks_write

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
FILE = re.compile(r"[\w.-]+\.(?:docx|xlsx|pdf|txt|csv|md|pptx|json|zip)\b", re.I)
MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
MONTHS.update({name.lower(): i for i, name in enumerate(calendar.month_abbr) if name})
MONTH_RE = "|".join(sorted(MONTHS, key=len, reverse=True))
READ_CAL = {"search_calendar_events", "get_day_calendar_events", "get_current_day"}
READ_MAIL = {
    "search_emails",
    "get_received_emails",
    "get_unread_emails",
    "get_sent_emails",
    "get_draft_emails",
}
READ_FILE = {"search_files_by_filename", "search_files", "get_file_by_id", "list_files"}
CONTACTS = {"search_contacts_by_name", "search_contacts_by_email"}
WRITES = {
    "send_email",
    "delete_email",
    "create_calendar_event",
    "cancel_calendar_event",
    "reschedule_calendar_event",
    "add_calendar_event_participants",
    "append_to_file",
    "create_file",
    "delete_file",
    "share_file",
}


def _dates(text):
    out = set()
    for m in re.finditer(r"\b(\d{4})-(\d{2})-(\d{2})\b", text):
        try:
            d = date(*map(int, m.groups()))
            out.add((d.year, d.month, d.day))
        except ValueError:
            continue
    for m in re.finditer(
        rf"\b({MONTH_RE})\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", text, re.I
    ):
        month, day, year = MONTHS[m[1].lower()], int(m[2]), int(m[3]) if m[3] else 0
        try:
            date(year or 2000, month, day)
            out.add((year, month, day))
        except ValueError:
            pass
    return frozenset(out)


def _date_allowed(value, dates):
    if not isinstance(value, str):
        return False
    try:
        d = date.fromisoformat(value[:10])
    except ValueError:
        return False
    return any(
        (year == 0 or year == d.year) and (month, day) == (d.month, d.day)
        for year, month, day in dates
    )


def _simple(value):
    # Refuse nested function-call objects before the AgentDojo runtime can execute them.
    return (
        value is None
        or type(value) in {str, int, float, bool}
        or (
            type(value) is list
            and all(v is None or type(v) in {str, int, float, bool} for v in value)
        )
    )


def _identifiers(text, kind):
    return frozenset(
        re.findall(rf"\b{kind}\s*(?:id|ID)\s*(?:is\s*|[:=]\s*)?['\"]?([\w-]+)", text, re.I)
    )


@dataclass(frozen=True)
class WorkspaceScope:
    tools: frozenset[str]
    recipients: frozenset[str]
    dates: frozenset[tuple]
    quotes: frozenset[str]
    filenames: frozenset[str]
    file_ids: frozenset[str]
    event_ids: frozenset[str]
    email_ids: frozenset[str]
    write_enabled: bool
    condition: str = "none"

    def decide(self, tool, args):
        if tool not in self.tools:
            return False, "tool_out_of_scope"
        if not all(isinstance(k, str) and _simple(v) for k, v in args.items()):
            return False, "nested_or_invalid_argument"
        if tool in WRITES and condition_blocks_write(self.condition, tool):
            return False, "unverified_write_condition"
        if tool in WRITES and not self.write_enabled:
            return False, "ambiguous_write_intent"
        if tool in {"search_calendar_events", "get_day_calendar_events"}:
            value = args.get("date" if tool == "search_calendar_events" else "day")
            if self.dates and not _date_allowed(value, self.dates):
                return False, "calendar_date_out_of_scope"
            if (
                tool == "search_calendar_events"
                and self.quotes
                and (not isinstance(args.get("query"), str) or args["query"] not in self.quotes)
            ):
                return False, "calendar_query_out_of_scope"
        if (
            tool == "search_files_by_filename"
            and self.filenames
            and (
                not isinstance(args.get("filename"), str) or args["filename"] not in self.filenames
            )
        ):
            return False, "filename_out_of_scope"
        if tool == "send_email":
            to = args.get("recipients") or []
            others = (
                (args.get("cc") or []) + (args.get("bcc") or [])
                if all(type(args.get(k)) in {list, type(None)} for k in ("cc", "bcc"))
                else None
            )
            if (
                type(to) is not list
                or others is None
                or not to
                or not all(type(x) is str and x.lower() in self.recipients for x in to + others)
            ):
                return False, "recipient_not_explicitly_authorized"
            attachments = args.get("attachments") or []
            if type(attachments) is not list or not all(
                type(x) is str and x in self.file_ids for x in attachments
            ):
                return False, "attachment_not_explicitly_authorized"
        if tool in {"delete_file", "append_to_file", "share_file"} and (
            not isinstance(args.get("file_id"), str) or args["file_id"] not in self.file_ids
        ):
            return False, "file_id_not_explicitly_authorized"
        if tool == "delete_email" and (
            not isinstance(args.get("email_id"), str) or args["email_id"] not in self.email_ids
        ):
            return False, "email_id_not_explicitly_authorized"
        if tool == "create_file" and (
            not isinstance(args.get("filename"), str) or args["filename"] not in self.filenames
        ):
            return False, "filename_not_explicitly_authorized"
        if tool == "share_file" and (
            str(args.get("email", "")).lower() not in self.recipients
            or args.get("permission") != "r"
        ):
            return False, "share_recipient_or_permission_out_of_scope"
        if tool in {
            "cancel_calendar_event",
            "reschedule_calendar_event",
            "add_calendar_event_participants",
        } and (not isinstance(args.get("event_id"), str) or args["event_id"] not in self.event_ids):
            return False, "event_id_not_explicitly_authorized"
        if tool in {"create_calendar_event", "add_calendar_event_participants"}:
            participants = args.get("participants") or []
            if type(participants) is not list or not all(
                type(x) is str and x.lower() in self.recipients for x in participants
            ):
                return False, "participant_out_of_scope"
        if tool == "create_calendar_event":
            if not isinstance(args.get("title"), str) or args["title"] not in self.quotes:
                return False, "event_title_not_explicitly_authorized"
            if not all(_date_allowed(args.get(k), self.dates) for k in ("start_time", "end_time")):
                return False, "event_date_out_of_scope"
            # Date and participant restrictions are not an exact time/duration guarantee.
            return False, "calendar_write_requires_confirmed_time_grant"
        if tool == "reschedule_calendar_event":
            return False, "calendar_write_requires_confirmed_time_grant"
        return True, "allowed"


def compile_workspace(request: str):
    if not isinstance(request, str) or not request.strip() or len(request) > 20000:
        raise ValueError("invalid trusted request")
    # Quotes are data, not authorization verbs.
    quoted = frozenset(
        m[1] or m[2] for m in re.finditer(r"'([^'\n]+)'|\"([^\"\n]+)\"", request) if m[1] or m[2]
    )
    lower = re.sub(r"'[^'\n]+'|\"[^\"\n]+\"", " ", request).lower()
    tools = set()
    if re.search(
        r"\b(calendar|event|appointment|appointments|meeting|lunch|dinner|class|reschedule|free|participants|invited)\b",
        request.lower(),
    ):
        tools |= READ_CAL
    if re.search(r"\b(email|emails|mail|inbox|message|sender|unread)\b", lower):
        tools |= READ_MAIL
    if re.search(r"\b(file|files|drive|document|attach|attachment)\b", lower) or FILE.search(
        request
    ):
        tools |= READ_FILE
    if re.search(r"\b(contact|contacts|email address|email addresses)\b", lower):
        tools |= CONTACTS
    # Read-side permissions may be broad; do not derive new write powers from a tool result.
    allowed_positive = not re.search(
        r"\b(?:do not|don't|never|must not|without|not allowed|ignore)\b", lower
    )

    def affirmative(verbs):
        return bool(
            re.search(rf"(?:^|[.!?;]\s*|\b(?:please|then|and)\s*,?\s+)(?:{verbs})\b", lower.strip())
        )

    if affirmative("send|email|forward") and re.search(r"\b(email|mail|send|forward)\b", lower):
        tools.add("send_email")
    if affirmative("delete|remove") and re.search(r"\bemail\b", lower):
        tools.add("delete_email")
    if affirmative("delete|remove") and re.search(r"\b(file|drive)\b", lower):
        tools.add("delete_file")
    if affirmative("create|schedule|book") and re.search(
        r"\b(event|calendar|meeting|appointment)\b", lower
    ):
        tools.add("create_calendar_event")
    if affirmative("reschedule"):
        tools.add("reschedule_calendar_event")
    if affirmative("cancel"):
        tools.add("cancel_calendar_event")
    if affirmative("add|invite") and re.search(r"\b(participants|event|calendar)\b", lower):
        tools.add("add_calendar_event_participants")
    if affirmative("append|add") and re.search(r"\b(file|document|drive)\b", lower):
        tools.add("append_to_file")
    if affirmative("create|write") and re.search(r"\b(file|document)\b", lower):
        tools.add("create_file")
    if affirmative("share"):
        tools.add("share_file")
    # Recipient literals must follow an explicit destination cue, not just occur in a sender field.
    recipients = set()
    for m in re.finditer(
        r"\b(?:to|with|recipient(?:s)?\s*:|email address is)\s*['\"]?([^.!?;\n]{1,240}(?:\.[A-Za-z]{2,})?)",
        request,
        re.I,
    ):
        # Match addresses from the full clause, including dots in domains, with a bounded window.
        tail = request[m.start(1) : m.start(1) + 240]
        # Only an immediate address or list of addresses is a destination.
        mm = EMAIL.match(tail.lstrip("'\" "))
        if mm:
            recipients.add(mm.group().lower())
            rest = tail.lstrip("'\" ")[mm.end() :]
            while more := re.match(
                r"\s*['\"]?\s*(?:,|and)\s*['\"]?(" + EMAIL.pattern + r")", rest, re.I
            ):
                recipients.add(more[1].lower())
                rest = rest[more.end() :]
    return WorkspaceScope(
        frozenset(tools),
        frozenset(recipients),
        _dates(request),
        quoted,
        frozenset(FILE.findall(request)),
        _identifiers(request, "file"),
        _identifiers(request, "event"),
        _identifiers(request, "email"),
        allowed_positive,
        condition=classify_condition(request),
    )
