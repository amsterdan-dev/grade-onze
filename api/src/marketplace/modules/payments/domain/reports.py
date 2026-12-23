"""Commercial sales are distinct from provider deliveries and cash transfers."""

from dataclasses import dataclass
from datetime import UTC, date
from typing import Literal
from uuid import UUID

from .ledger import FinanceConflict
from .payouts import SettlementMovement, between


@dataclass(frozen=True, slots=True)
class Period:
    start: date
    end: date
    cost_per_order_cents: int

    def __post_init__(self) -> None:
        cost = self.cost_per_order_cents
        if type(cost) is not int or not 0 <= cost <= 100_000_000:
            raise FinanceConflict
        if not 0 <= (self.end - self.start).days < 31:
            raise FinanceConflict


@dataclass(frozen=True, slots=True)
class SalesLine:
    order_id: UUID
    source: Literal["direct", "team"]
    sales: int
    captured_cents: int
    refunded_cents: int
    commission_cents: int
    seller_cents: int
    transferred_cents: int


@dataclass(frozen=True, slots=True)
class SalesTotals:
    sales: int
    captured_cents: int
    refunded_cents: int
    commission_cents: int
    seller_cents: int
    transferred_cents: int
    base_cost_cents: int
    extra_cost_cents: int
    margin_cents: int


def sales_line(
    period: Period,
    order_id: UUID,
    source: Literal["direct", "team"],
    movements: tuple[SettlementMovement, ...],
) -> SalesLine:
    amounts = between(movements, period.start, period.end)
    sold = any(
        row.kind == "capture" and period.start <= row.at.astimezone(UTC).date() <= period.end
        for row in movements
    )
    return SalesLine(
        order_id,
        source,
        int(sold),
        amounts.captured_cents,
        amounts.refunded_cents,
        amounts.commission_cents,
        amounts.seller_cents,
        amounts.transferred_cents,
    )


def summarize(period: Period, lines: tuple[SalesLine, ...], extra: tuple[int, ...]) -> SalesTotals:
    sales = sum(row.sales for row in lines)
    seller = sum(row.seller_cents for row in lines)
    base = period.cost_per_order_cents * sales
    costs = sum(extra)
    return SalesTotals(
        sales,
        sum(row.captured_cents for row in lines),
        sum(row.refunded_cents for row in lines),
        sum(row.commission_cents for row in lines),
        seller,
        sum(row.transferred_cents for row in lines),
        base,
        costs,
        seller - base - costs,
    )
