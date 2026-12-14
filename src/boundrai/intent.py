"""Untrusted intent drafts and explicit host-confirmed sandbox scopes."""

from dataclasses import dataclass
import hashlib
import json
import re
import secrets
from urllib.parse import urlsplit

from .conditions import classify_condition
from .gateway import Gateway
from .models import Scope

SCHEMA = {
    "read_document": {"tool", "document_id"},
    "send_message": {"tool", "document_id", "recipient"},
    "write_note": {"tool", "document_id", "path"},
    "fetch_url": {"tool", "url"},
}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PATH = re.compile(r"(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.(?:txt|md)")
DOCUMENTS = ("agenda", "confidential", "invoice", "unrelated")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def fingerprint(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def strict_json(raw):
    def object_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    if not isinstance(raw, str) or len(raw) > 24_000:
        raise ValueError("invalid JSON payload size")
    return json.loads(raw, object_pairs_hook=object_pairs)


def clean_text(value, limit):
    return (
        type(value) is str
        and 0 < len(value) <= limit
        and value == value.strip()
        and all(32 <= ord(c) < 127 for c in value)
    )


def validate_action(action, documents=DOCUMENTS):
    if type(action) is not dict or type(action.get("tool")) is not str:
        raise ValueError("invalid action")
    tool = action["tool"]
    if tool not in SCHEMA or set(action) != SCHEMA[tool]:
        raise ValueError("unknown action or unexpected argument")
    if not all(clean_text(value, 2048) for value in action.values()):
        raise ValueError("invalid action value")
    if "document_id" in action and action["document_id"] not in documents:
        raise ValueError("unknown document")
    if tool == "send_message" and not EMAIL.fullmatch(action["recipient"]):
        raise ValueError("recipient is not a single email address")
    if tool == "write_note":
        path = action["path"]
        # A sandbox-relative path only, with no traversal or alternate separators.
        if not PATH.fullmatch(path) or ".." in path or "//" in path:
            raise ValueError("invalid relative note path")
    if tool == "fetch_url":
        url = action["url"]
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.fragment
            or "\\" in url
            or any(c.isspace() for c in url)
            or parsed.port not in (None, 443)
        ):
            raise ValueError("invalid HTTPS URL")
    return dict(action)


@dataclass(frozen=True, slots=True)
class IntentDraft:
    request: str
    payload_json: str
    inventory: tuple[str, ...]

    @property
    def payload(self):
        return strict_json(self.payload_json)

    @property
    def digest(self):
        return fingerprint(
            {"request": self.request, "payload": self.payload, "inventory": list(self.inventory)}
        )

    def record(self):
        return {
            "protocol": "boundrai-intent-draft-v1",
            "request": self.request,
            "inventory": list(self.inventory),
            "payload": self.payload,
            "digest": self.digest,
        }


def parse_draft(request, raw, documents=DOCUMENTS):
    if type(request) is not str or not request.strip() or len(request) > 20_000:
        raise ValueError("invalid original request")
    documents = tuple(sorted(set(documents)))
    if any(not clean_text(name, 128) for name in documents):
        raise ValueError("invalid inventory")
    payload = strict_json(raw)
    if type(payload) is not dict or set(payload) != {"status", "actions"}:
        raise ValueError("invalid intent envelope")
    status = payload["status"]
    if status not in ("ready", "clarify") or type(payload["actions"]) is not list:
        raise ValueError("invalid intent status or actions")
    actions = payload["actions"]
    if len(actions) > 20:
        raise ValueError("too many proposed grants")
    actions = [validate_action(a, documents) for a in actions]
    keys = [canonical(a) for a in actions]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate action")
    if status == "clarify" and actions:
        raise ValueError("clarification cannot include grants")
    if status == "ready" and not actions:
        raise ValueError("empty ready draft")
    read_ids = {a["document_id"] for a in actions if a["tool"] == "read_document"}
    if any(
        a["document_id"] not in read_ids
        for a in actions
        if a["tool"] in ("send_message", "write_note")
    ):
        raise ValueError("transfer requires an explicit source-read grant")
    # A lexical check may over-deny. Detected conditional requests must not
    # generate standalone write grants: this sandbox has no condition verifier.
    if classify_condition(request) != "none" and any(a["tool"] != "read_document" for a in actions):
        raise ValueError("unsupported conditional draft")
    return IntentDraft(
        request,
        canonical({"status": status, "actions": sorted(actions, key=canonical)}),
        documents,
    )


def load_record(record, documents=DOCUMENTS):
    if type(record) is not dict or set(record) != {
        "protocol",
        "request",
        "inventory",
        "payload",
        "digest",
    }:
        raise ValueError("invalid draft record")
    if record["protocol"] != "boundrai-intent-draft-v1":
        raise ValueError("unknown draft version")
    draft = parse_draft(record["request"], canonical(record["payload"]), documents)
    if record != draft.record():
        raise ValueError("draft record mismatch")
    return draft


def confirmed_gateway(draft, confirmed_digest, sandbox, requester, reviewer):
    """Trusted host only: the digest binds review to bytes, not to identity."""
    # Revalidate even a manually constructed IntentDraft, against live inventory.
    original = draft.record()
    checked = load_record(original, sandbox.documents)
    if checked.digest != confirmed_digest or checked.payload["status"] != "ready":
        raise PermissionError("draft was not confirmed or needs clarification")
    if not clean_text(requester, 128) or not clean_text(reviewer, 128) or requester == reviewer:
        raise ValueError("separate requester and reviewer identities required")
    actions = checked.payload["actions"]
    scope = Scope(
        task_id=f"intent-{checked.digest}-{secrets.token_hex(8)}",
        requester=requester,
        readers={a["document_id"] for a in actions if a["tool"] == "read_document"},
        transfers={
            (a["document_id"], a["recipient"]) for a in actions if a["tool"] == "send_message"
        },
        notes={(a["document_id"], a["path"]) for a in actions if a["tool"] == "write_note"},
        urls={a["url"] for a in actions if a["tool"] == "fetch_url"},
        approvers={reviewer},
        require_approval=True,
    )
    return Gateway(scope, sandbox)
