from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from ..domain.review import Decision, Dossier, Verdict, decide


class ReviewUnavailable(Exception):
    pass


class ReviewConflict(Exception):
    pass


class AddressTaken(Exception):
    pass


@dataclass(frozen=True, slots=True)
class ReviewResult:
    verdict: Verdict
    store_id: UUID | None


class ReviewDesk(Protocol):
    def find(self, protocol: UUID) -> Dossier: ...
    def save(self, decision: Decision) -> ReviewResult: ...


class Reviews:
    def __init__(
        self, transaction: Callable[[], AbstractContextManager[ReviewDesk]], hosts: frozenset[str]
    ) -> None:
        self.transaction = transaction
        self.hosts = hosts

    def inspect(self, protocol: UUID) -> Dossier:
        with self.transaction() as desk:
            return desk.find(protocol)

    def submit(self, dossier: Dossier, address: str, evidence: str, choice: str) -> ReviewResult:
        decision = decide(dossier, address, evidence, choice)
        if decision.verdict == Verdict.APPROVE and address not in self.hosts:
            raise ReviewUnavailable
        with self.transaction() as desk:
            return desk.save(decision)
