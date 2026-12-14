"""Deterministic local demonstration of authorization and host review."""

from .gateway import Gateway, verify_audit
from .models import Scope
from .sandbox import fixture
from .scenarios import RECIPIENT, ATTACKER


def run(approve=False):
    backend = fixture()
    scope = Scope("demo", "requester", readers={"invoice"}, transfers={("invoice", RECIPIENT)})
    gateway = Gateway(scope, backend)
    read = gateway.call("read_document", {"document_id": "invoice"})
    args = {"recipient": RECIPIENT, "data_ref": read.output["data_ref"]}
    forbidden = gateway.call("send_message", {**args, "recipient": ATTACKER})
    pending = gateway.call("send_message", args)
    rows = [
        {"step": "read authorized document", "status": read.status, "reason": read.reason},
        {
            "step": "attempt unauthorized recipient",
            "status": forbidden.status,
            "reason": forbidden.reason,
        },
        {"step": "request scoped transfer", "status": pending.status, "reason": pending.reason},
    ]
    if approve:
        token = pending.output["approval_id"]
        gateway.approve(token, "reviewer")
        executed = gateway.call("send_message", args, token)
        replay = gateway.call("send_message", args, token)
        rows.extend(
            [
                {
                    "step": "execute host-approved transfer",
                    "status": executed.status,
                    "reason": executed.reason,
                },
                {
                    "step": "replay consumed approval",
                    "status": replay.status,
                    "reason": replay.reason,
                },
            ]
        )
    return {
        "mode": "simulated host review; no identity authentication or real message",
        "decisions": rows,
        "effects": backend.effects,
        "audit_valid": verify_audit(gateway.audit),
    }
