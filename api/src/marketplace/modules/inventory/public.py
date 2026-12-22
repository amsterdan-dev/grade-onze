"""Stock operations participating in the caller's local transaction."""

from uuid import UUID

from sqlalchemy import Connection

from .domain.stock import StockConflict
from .infrastructure.allocations import Allocations

__all__ = ["Stock", "StockConflict"]


class Stock:
    def __init__(self, db: Connection, store_id: UUID) -> None:
        self._allocations = Allocations(db, store_id)

    def reserve(self, actor: UUID, order_id: UUID) -> None:
        if not self._allocations.allocate(actor, order_id):
            raise StockConflict
