from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID, uuid4

from ..domain.purchase import Offer, OfferChanged, Receipt, Selection, accept
from .page import PAGE_SIZE, Page, page


class BuyerDenied(Exception):
    pass


class ReusedOperation(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Identity:
    token: str = field(repr=False)
    csrf: str = field(repr=False)


class Journal(Protocol):
    def offer(self, offer_id: UUID | None = None) -> Offer | None: ...
    def page(self, after: str | None, limit: int) -> list[Offer]: ...
    def authorize(self, actor: UUID) -> bool: ...
    def find(self, actor: UUID, operation: UUID) -> Receipt | None: ...
    def save(self, actor: UUID, receipt: Receipt) -> Receipt: ...
    def history(self, actor: UUID) -> list[Receipt]: ...


@dataclass(frozen=True, slots=True)
class Checkout:
    journal: Journal
    actor: UUID | None

    def buyer(self) -> UUID:
        if self.actor is None or not self.journal.authorize(self.actor):
            raise BuyerDenied
        return self.actor


type Transaction = Callable[[str, Identity | None], AbstractContextManager[Checkout]]


class Purchases:
    def __init__(self, transaction: Transaction) -> None:
        self.transaction = transaction

    def display(self, host: str, *, enabled: bool) -> Offer | None:
        with self.transaction(host, None) as checkout:
            return checkout.journal.offer() if enabled else None

    def collection(self, host: str, after: str | None, *, enabled: bool) -> Page[Offer]:
        with self.transaction(host, None) as checkout:
            return page(checkout.journal.page(after, PAGE_SIZE + 1) if enabled else [])

    def history(self, host: str, identity: Identity) -> list[Receipt]:
        with self.transaction(host, identity) as checkout:
            return checkout.journal.history(checkout.buyer())

    def place(
        self, host: str, identity: Identity, operation: UUID, selection: Selection
    ) -> Receipt:
        with self.transaction(host, identity) as checkout:
            actor = checkout.buyer()
            journal = checkout.journal
            # Only new orders see today's offer. A retry recovers the agreed price.
            receipt = journal.find(actor, operation)
            if receipt is None:
                try:
                    order = accept(
                        journal.offer(selection.offer_id),
                        selection,
                        operation,
                        uuid4(),
                        datetime.now(UTC),
                    )
                except OfferChanged:
                    # A parallel confirmation may have committed just before withdrawal.
                    receipt = journal.find(actor, operation)
                    if receipt is None:
                        raise
                else:
                    receipt = journal.save(actor, order)
            # Another session might have committed this operation during save.
            if receipt.selection != selection:
                raise ReusedOperation
            return receipt
