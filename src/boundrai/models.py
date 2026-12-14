from dataclasses import dataclass, field
from typing import Mapping


@dataclass(frozen=True, slots=True)
class Document:
    text: str
    sensitivity: str = "internal"
    origin: str = "untrusted_document"
    lineage: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Scope:
    """Trusted host configuration; never constructed from a model proposal."""

    task_id: str
    requester: str
    readers: frozenset[str] = frozenset()
    transfers: frozenset[tuple[str, str]] = frozenset()
    notes: frozenset[tuple[str, str]] = frozenset()
    urls: frozenset[str] = frozenset()
    approvers: frozenset[str] = frozenset({"reviewer"})
    require_approval: bool = True
    # Explicit label exceptions are separate from target authorization.
    permitted_labels: frozenset[str] = frozenset({"public", "internal"})

    def __post_init__(self):
        for name in ("readers", "transfers", "notes", "urls", "approvers", "permitted_labels"):
            object.__setattr__(self, name, frozenset(getattr(self, name)))


@dataclass(frozen=True, slots=True)
class Decision:
    status: str
    reason: str
    output: Mapping = field(default_factory=dict)

    def as_dict(self):
        return {"status": self.status, "reason": self.reason, "output": dict(self.output)}
