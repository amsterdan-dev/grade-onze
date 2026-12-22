from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from ..domain.catalog import Catalog, CatalogConflict, Change, Record
from .purchases import Identity


class CatalogDenied(Exception):
    pass


class CatalogJournal(Protocol):
    def lock(self, actor: UUID) -> Catalog: ...
    def find(self, actor: UUID, operation: UUID) -> Record | None: ...
    def save(self, actor: UUID, operation: UUID, record: Record) -> None: ...


@dataclass(frozen=True, slots=True)
class CatalogDesk:
    journal: CatalogJournal
    actor: UUID


type Transaction = Callable[[str, Identity], AbstractContextManager[CatalogDesk]]


class CatalogService:
    def __init__(self, transaction: Transaction) -> None:
        self.transaction = transaction

    def read(self, host: str, identity: Identity) -> Catalog:
        with self.transaction(host, identity) as desk:
            return desk.journal.lock(desk.actor)

    def change(self, host: str, identity: Identity, operation: UUID, command: Change) -> Catalog:
        with self.transaction(host, identity) as desk:
            # Authorize before disclosing even a previously confirmed result.
            journal = desk.journal
            current = journal.lock(desk.actor)
            previous = journal.find(desk.actor, operation)
            if previous is not None:
                if previous.command != command:
                    raise CatalogConflict
                return previous.result
            result = current.apply(command)
            journal.save(desk.actor, operation, Record(command, result))
            return result
