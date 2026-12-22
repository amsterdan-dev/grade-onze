from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

Result = Literal["done", "held", "revoked", "pending"]


@dataclass(frozen=True, slots=True)
class Lease:
    store: UUID
    task: UUID
    holder: UUID
    generation: int
    until: datetime


@dataclass(frozen=True, slots=True)
class Task:
    kind: str
    actor: UUID | None
    reference: UUID | None


class Actions(Protocol):
    def export(self, actor: UUID) -> bool: ...
    def purge(self) -> None: ...
    def reconcile(self, reference: UUID) -> bool: ...


class StaleLease(Exception):
    """A late result must roll back, including any staged output."""


def handle(task: Task, actions: Actions) -> Result:
    match task:
        case Task("export", UUID() as actor, None):
            return "done" if actions.export(actor) else "revoked"
        case Task("cleanup", None, None):
            actions.purge()
            return "pending"
        case Task("reconcile", None, UUID() as reference):
            return "done" if actions.reconcile(reference) else "held"
        case _:
            return "held"
