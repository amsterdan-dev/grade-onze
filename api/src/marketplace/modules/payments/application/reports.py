"""A fresh, store-authorized snapshot. The audit receipt never contains its rows."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from ..domain.reports import SalesLine, SalesTotals


@dataclass(frozen=True, slots=True)
class ExtraCost:
    reference: UUID
    source: Literal["order", "campaign"]
    action: Literal["reuse", "remake", "exchange", "replace"]
    reason: str
    at: datetime
    cost_cents: int


@dataclass(frozen=True, slots=True)
class OverdueLot:
    campaign_id: UUID
    order_id: UUID
    due_at: datetime
    remaining: int


@dataclass(frozen=True, slots=True)
class SalesReport:
    host: str
    start: date
    end: date
    currency: Literal["BRL"]
    cost_per_order_cents: int
    revision: str
    totals: SalesTotals
    rows: tuple[SalesLine, ...]
    extra_costs: tuple[ExtraCost, ...]
    overdue: tuple[OverdueLot, ...]
