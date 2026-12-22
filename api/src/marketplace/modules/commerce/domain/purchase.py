from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


class OfferChanged(Exception):
    pass


class InvalidSelection(Exception):
    pass


SIZES = ("P", "M", "G", "GG")
MAX_QUANTITY = 10


@dataclass(frozen=True, slots=True)
class Offer:
    id: UUID
    sku: str
    name: str
    revision: int
    unit_cents: int
    sizes: tuple[str, ...] = SIZES


@dataclass(frozen=True, slots=True)
class Selection:
    offer_id: UUID
    sku: str
    revision: int
    size: str
    quantity: int


@dataclass(frozen=True, slots=True)
class Receipt:
    id: UUID
    operation: UUID
    selection: Selection
    name: str
    unit_cents: int
    placed_at: datetime

    @property
    def total_cents(self) -> int:
        return self.selection.quantity * self.unit_cents


def accept(
    offer: Offer | None, selection: Selection, operation: UUID, order_id: UUID, now: datetime
) -> Receipt:
    if (
        type(selection.quantity) is not int
        or not 1 <= selection.quantity <= MAX_QUANTITY
        or selection.size not in SIZES
    ):
        raise InvalidSelection
    if (
        offer is None
        or selection.offer_id != offer.id
        or selection.sku != offer.sku
        or selection.revision != offer.revision
    ):
        raise OfferChanged
    if selection.size not in offer.sizes:
        raise InvalidSelection
    return Receipt(order_id, operation, selection, offer.name, offer.unit_cents, now)
