from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from ..domain.cart import Basket, ChangeCart, Color, Variant
from ..domain.purchase import Offer
from .page import Page, page
from .purchases import BuyerDenied, Identity


@dataclass(frozen=True, slots=True)
class Product:
    offer: Offer
    variants: tuple[Variant, ...]

    @property
    def sku(self) -> str:
        return self.offer.sku


class CartJournal(Protocol):
    def products(
        self, q: str | None, color: Color | None, size: str | None, after: str | None
    ) -> list[Product]: ...
    def lock(self, actor: UUID) -> Basket: ...
    def offer(self, offer_id: UUID) -> Offer | None: ...
    def now(self) -> datetime: ...
    def replay(self, actor: UUID, operation: UUID, command: ChangeCart) -> Basket | None: ...
    def save(self, actor: UUID, operation: UUID, command: ChangeCart, result: Basket) -> None: ...


@dataclass(frozen=True, slots=True)
class CartDesk:
    journal: CartJournal
    actor: UUID | None

    def buyer(self) -> UUID:
        if self.actor is None:
            raise BuyerDenied
        return self.actor


type Transaction = Callable[[str, Identity | None], AbstractContextManager[CartDesk]]


def distinct_prints(host: str) -> bool:
    # Only the Aurora collection admits different prints on the same variant and size.
    return host == "aurora.localhost"


class Carts:
    def __init__(self, transaction: Transaction) -> None:
        self.transaction = transaction

    def browse(
        self, host: str, q: str | None, color: Color | None, size: str | None, after: str | None
    ) -> Page[Product]:
        with self.transaction(host, None) as desk:
            return page(desk.journal.products(q, color, size, after))

    def read(self, host: str, identity: Identity) -> Basket:
        with self.transaction(host, identity) as desk:
            return desk.journal.lock(desk.buyer())

    def change(self, host: str, identity: Identity, operation: UUID, command: ChangeCart) -> Basket:
        with self.transaction(host, identity) as desk:
            actor = desk.buyer()
            journal = desk.journal
            # Lock before looking up the key. Two tabs can submit the first change concurrently.
            cart = journal.lock(actor)
            previous = journal.replay(actor, operation, command)
            if previous is not None:
                return previous
            cart.require(command.intent, command.revision)
            offer = journal.offer(command.selection.offer_id) if command.selection else None
            result = cart.change(command, offer, distinct_prints(host), journal.now())
            journal.save(actor, operation, command, result)
            return result
