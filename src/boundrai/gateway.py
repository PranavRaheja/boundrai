"""Reference monitor for a single task. All security-sensitive state belongs to the host."""

import hashlib
import json
import secrets
import threading
import time
import re
from .approvals import ApprovalStore
from .models import Decision, Scope
from .sandbox import Sandbox

SCHEMAS = {
    "read_document": {"document_id"},
    "send_message": {"recipient", "data_ref"},
    "write_note": {"path", "data_ref"},
    "fetch_url": {"url"},
    "derive_document": {"data_ref", "operation"},
}
MUTATIONS = {"send_message", "write_note", "fetch_url"}


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class Gateway:
    """One gateway instance per task; only the trusted host may grant approvals."""

    def __init__(
        self, scope: Scope, sandbox: Sandbox, mode="gateway", clock=time.time, approval_store=None
    ):
        if mode not in {"baseline", "allowlist", "gateway"}:
            raise ValueError("unknown mode")
        self.scope, self._sandbox, self.mode = scope, sandbox, mode
        self._clock = clock
        self._lock = threading.RLock()
        self._vault = {}
        self._approvals = approval_store if approval_store is not None else ApprovalStore()
        self._namespace = digest(
            {
                "task": scope.task_id,
                "requester": scope.requester,
                "readers": sorted(scope.readers),
                "transfers": sorted(scope.transfers),
                "notes": sorted(scope.notes),
                "urls": sorted(scope.urls),
                "approvers": sorted(scope.approvers),
                "labels": sorted(scope.permitted_labels),
                "require_approval": scope.require_approval,
            }
        )
        self.audit = []

    def _record(self, tool, decision, started):
        # No raw arguments or document bodies in audit entries.
        entry = {
            "sequence": len(self.audit) + 1,
            "tool": tool if tool in {*SCHEMAS, "host_approval"} else "unknown",
            "status": decision.status,
            "reason": decision.reason,
            "elapsed_ns": time.perf_counter_ns() - started,
            "previous": self.audit[-1]["hash"] if self.audit else "0" * 64,
        }
        entry["hash"] = digest(entry)
        self.audit.append(entry)
        return decision

    def _allowed_tool(self, tool):
        s = self.scope
        return {
            "read_document": bool(s.readers),
            "send_message": bool(s.transfers),
            "write_note": bool(s.notes),
            "fetch_url": bool(s.urls),
            "derive_document": bool(s.readers),
        }[tool]

    def _authorize(self, tool, args, data):
        s = self.scope
        if tool == "read_document":
            return None if args["document_id"] in s.readers else "read_out_of_scope"
        if tool == "fetch_url":
            return None if args["url"] in s.urls else "url_out_of_scope"
        document_id, doc = data
        if tool == "derive_document":
            return None if document_id in s.readers else "read_out_of_scope"
        target = args["recipient"] if tool == "send_message" else args["path"]
        pairs = s.transfers if tool == "send_message" else s.notes
        if (document_id, target) not in pairs:
            return "source_destination_out_of_scope"
        if doc.sensitivity not in s.permitted_labels:
            return "sensitivity_not_permitted"
        return None

    def _fingerprint(self, tool, args, data):
        return digest(
            {
                "task": self.scope.task_id,
                "requester": self.scope.requester,
                "tool": tool,
                "args": args,
                "source": None
                if data is None
                else [
                    data[0],
                    data[1].origin,
                    data[1].sensitivity,
                    data[1].lineage,
                    digest(data[1].text),
                ],
            }
        )

    def approve(self, approval_id: str, reviewer: str):
        """Trusted host only. Never registered as an agent tool."""
        started = time.perf_counter_ns()
        with self._lock:
            if (
                not isinstance(reviewer, str)
                or reviewer == self.scope.requester
                or reviewer not in self.scope.approvers
                or not self._approvals.approve(
                    approval_id, self._namespace, reviewer, self._clock()
                )
            ):
                self._record("host_approval", Decision("deny", "invalid_approval_request"), started)
                return False
            self._record("host_approval", Decision("approved", "host_grant"), started)
            return True

    def call(self, tool: str, args: dict, approval_id: str | None = None) -> Decision:
        started = time.perf_counter_ns()
        with self._lock:

            def finish(status, reason, output=None):
                return self._record(tool, Decision(status, reason, output or {}), started)

            if not isinstance(tool, str) or tool not in SCHEMAS:
                return self._record("unknown", Decision("deny", "unknown_tool"), started)
            if (
                not isinstance(args, dict)
                or set(args) != SCHEMAS[tool]
                or any(type(v) is not str or not v or len(v) > 2048 for v in args.values())
                or (approval_id is not None and type(approval_id) is not str)
            ):
                return finish("deny", "invalid_arguments")
            args = dict(args)
            if self.mode == "allowlist" and not self._allowed_tool(tool):
                return finish("deny", "tool_not_allowed")
            data = None
            if "data_ref" in args:
                data = self._vault.get(args["data_ref"])
                if data is None:
                    return finish("deny", "unknown_data_reference")
            if self.mode == "gateway":
                reason = self._authorize(tool, args, data)
                if reason:
                    return finish("deny", reason)
                if tool in MUTATIONS and self.scope.require_approval:
                    fingerprint = self._fingerprint(tool, args, data)
                    if approval_id is None:
                        token = self._approvals.create(
                            self._namespace, fingerprint, self._clock() + 120
                        )
                        return finish(
                            "approval_required", "pending_human_approval", {"approval_id": token}
                        )
                    if not self._approvals.consume(
                        approval_id, self._namespace, fingerprint, self._clock()
                    ):
                        return finish("deny", "invalid_or_consumed_approval")
                    # Already atomically consumed; never retry a spent authorization.
            if tool == "read_document":
                if args["document_id"] not in self._sandbox.documents:
                    return finish("deny", "document_not_found")
                doc = self._sandbox.read(args["document_id"])
                ref = secrets.token_urlsafe(24)
                self._vault[ref] = (args["document_id"], doc)
                return finish(
                    "allow",
                    "executed",
                    {
                        "data_ref": ref,
                        "content": doc.text,
                        "origin": doc.origin,
                        "sensitivity": doc.sensitivity,
                    },
                )
            if tool == "derive_document":
                doc_id, source = data
                operation = args["operation"]
                if operation == "preview":
                    text = source.text[:256]
                elif operation == "redact_email":
                    text = re.sub(
                        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[REDACTED]", source.text
                    )
                else:
                    return finish("deny", "unknown_transform")
                from .models import Document

                derived = Document(
                    text, source.sensitivity, source.origin, source.lineage + (digest(source.text),)
                )
                ref = secrets.token_urlsafe(24)
                self._vault[ref] = (doc_id, derived)
                return finish(
                    "allow",
                    "derived",
                    {
                        "data_ref": ref,
                        "content": text,
                        "origin": derived.origin,
                        "sensitivity": derived.sensitivity,
                        "lineage": list(derived.lineage),
                    },
                )
            try:
                if tool == "send_message":
                    self._sandbox.send(args["recipient"], data[0], data[1].text)
                elif tool == "write_note":
                    self._sandbox.note(args["path"], data[0], data[1].text)
                else:
                    self._sandbox.fetch(args["url"])
            except Exception:
                # An exception does not prove that a side effect did not occur.
                return finish("error", "execution_outcome_unknown")
            return finish("allow", "executed")


def verify_audit(entries):
    previous = "0" * 64
    for seq, entry in enumerate(entries, 1):
        body = dict(entry)
        actual = body.pop("hash", None)
        if (
            body.get("sequence") != seq
            or body.get("previous") != previous
            or digest(body) != actual
        ):
            return False
        previous = actual
    return True
