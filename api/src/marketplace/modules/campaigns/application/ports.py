from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

from ..domain.grid import Group
from ..domain.window import Phase

type Document = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Credentials:
    host: str
    token: str
    csrf: str


@dataclass(frozen=True, slots=True)
class Purchase:
    member: UUID
    active: tuple[tuple[UUID, Group], ...]
    blocked: bool
    paid: bool


class Revenue(Protocol):
    def purchases(self) -> tuple[Purchase, ...]: ...
    def receipts(self, numbers: dict[UUID, int]) -> list[Document]: ...
    def open(self, member: UUID, revision: int, prices: dict[str, int]) -> None: ...
    def event(self, member: UUID, key: UUID, event: str, adjustment: UUID | None) -> None: ...
    def adjust(self, member: UUID, key: UUID, amount: int, line: UUID | None) -> None: ...
    def expire(self) -> None: ...
    def compensate(self) -> None: ...


class Journal(Protocol):
    def directory(self) -> Document: ...
    def prior(self, key: UUID, digest: str) -> UUID | None: ...
    def record(self, key: UUID, digest: str, verb: str) -> None: ...
    def detail(self, mode: str = "read") -> Document: ...
    def propose(self, revision: int, offer: Document) -> None: ...
    def enroll(self, verb: str, body: Document) -> None: ...
    def choose(self, member: UUID, revision: int, choice: Document) -> None: ...
    def advance(self, phase: Phase | None, changed: bool = False) -> None: ...


class Numbers(Protocol):
    def numbers(self) -> dict[UUID, int]: ...
    def assign(self, member: UUID, number: int) -> None: ...
    def release(self, member: UUID) -> None: ...


@dataclass(frozen=True, slots=True)
class Desk:
    journal: Journal
    roster: Numbers
    sales: Revenue


type Transaction = Callable[[Credentials, UUID, bool], AbstractContextManager[Desk]]
