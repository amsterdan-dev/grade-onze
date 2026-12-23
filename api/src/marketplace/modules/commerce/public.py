"""Ports used when composing the store and commerce in one unit of work."""

from typing import Protocol
from uuid import UUID

from .application.carts import CartDesk, CartJournal, Product
from .application.catalog import CatalogDesk, CatalogJournal
from .application.orders import Event, Mode, SaleDesk, Sales, SnapshotChanged
from .application.purchases import BuyerDenied, Checkout, Identity, Journal
from .application.team_sales import TeamPurchases
from .domain.cart import Basket, BasketLine, CartConflict, InvalidCart
from .domain.order import OrderConflict, RefundRequest, SoldLine
from .domain.team_sales import TeamConflict, TeamLine, TeamSale
from .infrastructure.team_sales import TeamJournal

__all__ = [
    "Basket",
    "BasketLine",
    "BuyerDenied",
    "CartAcceptance",
    "CartConflict",
    "CartDesk",
    "CartJournal",
    "CatalogDesk",
    "CatalogJournal",
    "Checkout",
    "Event",
    "Identity",
    "InvalidCart",
    "Journal",
    "Mode",
    "OrderConflict",
    "Product",
    "RefundRequest",
    "SaleDesk",
    "Sales",
    "SnapshotChanged",
    "SoldLine",
    "TeamConflict",
    "TeamJournal",
    "TeamLine",
    "TeamPurchases",
    "TeamSale",
]


class CartAcceptance(Protocol):
    """A review can be consumed only within the caller's checkout transaction."""

    def lock(self, actor: UUID) -> Basket: ...
    def convert(self, actor: UUID, intent: UUID, revision: int) -> Basket: ...
