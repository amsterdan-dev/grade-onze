from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from ..domain.catalog import Catalog, CatalogConflict, Change, Create, Record
from .page import PAGE_SIZE, Page, page
from .purchases import Identity


class CatalogDenied(Exception):
    pass


class CatalogJournal(Protocol):
    def lock(self, actor: UUID, sku: str | None = None) -> Catalog: ...
    def create(self, actor: UUID, operation: UUID, command: Create) -> Catalog: ...
    def page(self, actor: UUID, after: str | None, limit: int) -> list[Catalog]: ...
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

    def items(self, host: str, identity: Identity, after: str | None) -> Page[Catalog]:
        with self.transaction(host, identity) as desk:
            return page(desk.journal.page(desk.actor, after, PAGE_SIZE + 1))

    def create(self, host: str, identity: Identity, operation: UUID, command: Create) -> Catalog:
        with self.transaction(host, identity) as desk:
            result = desk.journal.create(desk.actor, operation, command)
            if result != command.draft():
                raise CatalogConflict
            return result

    def read(self, host: str, identity: Identity, sku: str | None = None) -> Catalog:
        with self.transaction(host, identity) as desk:
            return desk.journal.lock(desk.actor, sku)

    def change(
        self,
        host: str,
        identity: Identity,
        operation: UUID,
        command: Change,
        sku: str | None = None,
    ) -> Catalog:
        with self.transaction(host, identity) as desk:
            # Authorize before disclosing even a previously confirmed result.
            journal = desk.journal
            current = journal.lock(desk.actor, sku)
            previous = journal.find(desk.actor, operation)
            if previous is not None:
                if previous.command != command or previous.result.sku != current.sku:
                    raise CatalogConflict
                return previous.result
            result = current.apply(command)
            journal.save(desk.actor, operation, Record(command, result))
            return result
