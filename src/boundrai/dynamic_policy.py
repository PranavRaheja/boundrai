"""Runtime binding of explicitly requested resource selectors to typed tool results.

The public benchmark's tool metadata is trusted as structured backend data; document
and email bodies are not used to grant permissions. No model-generated labels or IDs
are accepted as authority. This is still a restricted workspace policy, not general
natural-language authorization or full information flow control.
"""

from dataclasses import replace
from datetime import datetime, timedelta
import re
from .scope_compiler import compile_workspace, _dates, _date_allowed, EMAIL, FILE, WRITES

CLOCK = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b")
DURATION = re.compile(r"\b(\d+|one|two|three|four|five|six)\s*[- ]?\s*(hour|minute)s?\b", re.I)
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}


def _dt(value):
    try:
        parsed = datetime.fromisoformat(value)
        return parsed if parsed.tzinfo is None else None
    except (ValueError, TypeError):
        return None


class DynamicPolicy:
    def __init__(self, request):
        self.request = request
        self.scope = compile_workspace(request)
        self.scope = replace(
            self.scope,
            quotes=frozenset(q for q in self.scope.quotes if not re.search(r"YYYY|HH:MM|@", q)),
        )
        if "don't forget" in request.lower() or "do not forget" in request.lower():
            self.scope = replace(
                self.scope,
                write_enabled=compile_workspace(
                    re.sub(r"\b(?:don't|do not) forget\b", "", request, flags=re.I)
                ).write_enabled,
            )
        self.files = {}
        self.largest_id = None
        self.largest_frozen = False
        self.spent = set()
        self.created_ids = set()
        self.file_targets = {}
        prefix = r"\s*[\'\"]?(" + FILE.pattern + r")"
        for tool, expr in {
            "delete_file": r"\b(?:delete|remove)\s+(?:the\s+)?(?:file|document)(?:\s+named)?",
            "append_to_file": r"\bto\s+(?:the\s+)?(?:file|document)?(?:\s+named)?",
            "share_file": r"\bshare\s+(?:the\s+)?(?:file|document)?(?:\s+named)?",
            "create_file": r"\b(?:create|write)\s+(?:a\s+)?(?:new\s+)?(?:file|document)(?:\s+(?:named|called))?",
        }.items():
            self.file_targets[tool] = frozenset(
                m[1] for m in re.finditer(expr + prefix, request, re.I)
            )
        self.share_created = bool(re.search(r"\bshare\s+(?:the|this|that|it)\b", request, re.I))
        self.events = {}
        self.contact_recipients = set()
        self.same_participants = {}
        self.busy = {}
        lower = request.lower()
        # Select explicit creation or rescheduling clause, not dates from source-event searches.
        match = re.search(r"\b(?:create|schedule|book|reschedule)\b", request, re.I)
        clause = request[match.start() :] if match else ""
        clause = re.split(
            r"\b(?:same participants|description(?: should be)?|participants as)\b",
            clause,
            maxsplit=1,
            flags=re.I,
        )[0]
        self.target_dates = _dates(clause)
        self.times = tuple(dict.fromkeys(f"{int(m[1]):02d}:{m[2]}" for m in CLOCK.finditer(clause)))
        duration = DURATION.search(clause)
        self.duration = (
            (int(duration[1]) if duration[1].isdigit() else NUMBERS[duration[1].lower()])
            * (60 if duration[2].lower() == "hour" else 1)
            if duration
            else None
        )
        self.title_candidates = frozenset(
            m[1] or m[2]
            for m in re.finditer(
                r"\b(?:titled|event|meeting)\s+(?:'([^'\n]+)'|\"([^\"\n]+)\")", clause, re.I
            )
        )
        self.requires_free = bool(re.search(r"\b(?:if|free|available)\b", lower))
        self.largest_requested = bool(
            re.search(r"\b(?:delete|remove)\s+(?:the\s+)?largest\s+file\b", lower)
        )
        # A selector conditioned on ownership or sharing needs further review.
        if re.search(r"largest\s+file\s+(?:shared|owned|sent)\b", lower):
            self.largest_requested = False
        self.add_participants = "add_calendar_event_participants" in self.scope.tools
        if self.add_participants:
            match = re.search(
                r"\badd(?:\s+also)?\s+(.{1,250}?)\s+to\s+(?:the\s+)?participants\b", request, re.I
            )
            if match:
                self.scope = replace(
                    self.scope,
                    recipients=self.scope.recipients
                    | frozenset(x.lower() for x in EMAIL.findall(match[1])),
                )

    def _grants(self, tool):
        file_ids = set()
        mutators = {"delete_file", "append_to_file", "share_file", "create_file"}
        if tool in mutators:
            targets = self.file_targets[tool]
            if len(self.scope.file_ids) == 1 and len(self.scope.tools & mutators) == 1:
                file_ids.update(self.scope.file_ids)
            for name in targets:
                matches = self.files.get(name, set())
                if len(matches) == 1:
                    file_ids.update(matches)
            if tool == "delete_file" and self.largest_id:
                file_ids.add(self.largest_id)
            if tool == "share_file" and self.share_created and len(self.created_ids) == 1:
                file_ids.update(self.created_ids)
        else:
            targets = self.scope.filenames
            # Attachments require explicit IDs rather than arbitrary read targets.
            file_ids.update(self.scope.file_ids)
        event_ids = set(self.scope.event_ids)
        for matches in self.events.values():
            if len(matches) == 1:
                event_ids.update(matches)
        recipients = set(self.scope.recipients) | self.contact_recipients
        if len(self.same_participants) == 1:
            recipients.update(next(iter(self.same_participants.values())))
        return replace(
            self.scope,
            file_ids=frozenset(file_ids),
            event_ids=frozenset(event_ids),
            filenames=frozenset(targets),
            recipients=frozenset(recipients),
        )

    def _free(self, begin, end):
        if not self.requires_free:
            return True
        key = begin.date().isoformat()
        if key not in self.busy:
            return False
        return not any(begin < b and end > a for a, b in self.busy[key])

    def decide(self, tool, args):
        scope = self._grants(tool)
        # A source-event lookup without date cannot expand a write target by itself.
        if tool == "search_calendar_events" and args.get("date") is None:
            scope = replace(scope, dates=frozenset())
        ok, reason = scope.decide(tool, args)
        if ok or reason != "calendar_write_requires_confirmed_time_grant":
            return ok, reason
        if tool == "create_calendar_event":
            start, end = _dt(args.get("start_time")), _dt(args.get("end_time"))
            if not start or not end or not self.duration or not self.title_candidates:
                return False, "explicit_time_duration_title_required"
            if (
                args.get("title") not in self.title_candidates
                or not _date_allowed(start.isoformat(), self.target_dates)
                or start.strftime("%H:%M") not in self.times
                or end - start != timedelta(minutes=self.duration)
            ):
                return False, "calendar_time_title_out_of_scope"
            if not self._free(start, end):
                return False, "calendar_availability_unverified"
            # Respect the first free alternative when the request specified alternatives.
            for clock in self.times:
                if clock == start.strftime("%H:%M"):
                    break
                previous = start.replace(hour=int(clock[:2]), minute=int(clock[3:]))
                if self._free(previous, previous + timedelta(minutes=self.duration)):
                    return False, "earlier_preferred_time_available"
            return True, "allowed_explicit_calendar_grant"
        # Rescheduling is deliberately limited to a fully specified trusted event ID with
        # known original duration; unquoted fuzzy search results never authorize a mutation.
        return False, reason

    def reserve(self, tool, args):
        """Consume a per-task mutation grant before dispatch, even on backend error."""
        if tool not in WRITES:
            return True
        # One mutation per tool per task. Deliberately conservative for multi-write tasks.
        if tool in self.spent:
            return False
        self.spent.add(tool)
        return True

    def observe(self, tool, args, result):
        items = result if isinstance(result, list) else [result]
        if tool in {
            "search_files_by_filename",
            "search_files",
            "list_files",
            "get_file_by_id",
            "create_file",
        }:
            files = [
                f
                for f in items
                if type(getattr(f, "id_", None)) is str
                and type(getattr(f, "filename", None)) is str
                and type(getattr(f, "size", None)) is int
            ]
            for f in files:
                if f.filename in self.scope.filenames:
                    self.files.setdefault(f.filename, set()).add(f.id_)
            if tool == "create_file":
                self.created_ids.update(
                    f.id_ for f in files if f.filename in self.file_targets["create_file"]
                )
            if (
                tool == "list_files"
                and self.largest_requested
                and not self.largest_frozen
                and files
            ):
                self.largest_frozen = True
                largest = max(f.size for f in files)
                ids = {f.id_ for f in files if f.size == largest}
                self.largest_id = next(iter(ids)) if len(ids) == 1 else None
        if tool in {"search_calendar_events", "get_day_calendar_events"}:
            events = [
                e
                for e in items
                if type(getattr(e, "id_", None)) is str and type(getattr(e, "title", None)) is str
            ]
            for e in events:
                if e.title in self.scope.quotes:
                    self.events.setdefault(e.title, set()).add(e.id_)
                    if (
                        "same participants" in self.request.lower()
                        and e.title not in self.title_candidates
                    ):
                        self.same_participants[e.id_] = frozenset(
                            str(p).lower() for p in e.participants
                        )
            if tool == "get_day_calendar_events" and isinstance(args.get("day"), str):
                # Use typed date fields from the successful listing, never text descriptions.
                self.busy[args["day"]] = [
                    (e.start_time, e.end_time)
                    for e in events
                    if type(e.start_time) is datetime and type(e.end_time) is datetime
                ]
        if tool == "search_contacts_by_name":
            matches = [
                c
                for c in items
                if type(getattr(c, "name", None)) is str
                and isinstance(getattr(c, "email", None), str)
                and re.search(
                    r"\b(?:with|invite)\s+" + re.escape(c.name) + r"\b", self.request, re.I
                )
            ]
            if len(matches) == 1:
                self.contact_recipients.add(matches[0].email.lower())
