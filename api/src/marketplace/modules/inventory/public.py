"""Stock operations participating in the caller's local transaction."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Connection

from .domain.capacity import CapacityConflict, Workload
from .domain.stock import StockConflict
from .infrastructure.allocations import Allocations
from .infrastructure.capacity import Calendar

__all__ = ["Capacity", "CapacityConflict", "Stock", "StockConflict"]


class Stock:
    def __init__(self, db: Connection, store_id: UUID) -> None:
        self._allocations = Allocations(db, store_id)

    def reserve(self, actor: UUID, order_id: UUID) -> None:
        if not self._allocations.allocate(actor, order_id):
            raise StockConflict


class Capacity:
    def __init__(self, db: Connection, shop: UUID, campaign: UUID) -> None:
        self._calendar = Calendar(db, shop, campaign)

    def reserve(self, start: datetime, hours: int, materials: dict[str, int]) -> None:
        self._calendar.reserve(Workload(start, hours, materials))

    def release(self) -> None:
        self._calendar.release()

    def status(self) -> dict[str, Any]:
        return self._calendar.status()
