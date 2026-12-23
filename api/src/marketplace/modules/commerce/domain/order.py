"""Commercial obligations. A financial refund need not cancel a physical unit."""

from dataclasses import dataclass, replace
from typing import Literal
from uuid import UUID


class OrderConflict(Exception):
    pass


@dataclass(frozen=True, slots=True)
class LineValue:
    id: UUID
    quantity: int
    unit_cents: int

    @property
    def gross(self) -> int:
        return self.quantity * self.unit_cents


@dataclass(frozen=True, slots=True)
class SoldLine:
    id: UUID
    quantity: int
    net_cents: int
    cancelled: int = 0

    def return_value(self, units: int) -> int:
        if units < 1 or units + self.cancelled > self.quantity:
            raise OrderConflict
        # Compute differences between cumulative values. The final unit takes the residue.
        start = self.net_cents * self.cancelled // self.quantity
        return self.net_cents * (self.cancelled + units) // self.quantity - start

    def cancellation_value(self, units: int, available_cents: int) -> int:
        # A previous discount may already cover part or all of these units.
        return min(self.return_value(units), available_cents)

    def cancel(self, units: int) -> SoldLine:
        self.return_value(units)
        return replace(self, cancelled=self.cancelled + units)


def allocate(lines: tuple[LineValue, ...], discount_cents: int) -> tuple[SoldLine, ...]:
    total = sum(line.gross for line in lines)
    if not 0 <= discount_cents < total or any(line.gross <= 0 for line in lines):
        raise OrderConflict
    # Round only once per order. Largest remainders distribute indivisible cents.
    parts = [divmod(line.gross * discount_cents, total) for line in lines]
    missing = discount_cents - sum(q for q, _ in parts)
    priority = sorted(range(len(lines)), key=lambda i: (-parts[i][1], i))
    extra = set(priority[:missing])
    return tuple(
        SoldLine(line.id, line.quantity, line.gross - parts[i][0] - (i in extra))
        for i, line in enumerate(lines)
    )


@dataclass(frozen=True, slots=True)
class RefundRequest:
    reason: Literal["discount", "cancel"]
    line_id: UUID | None
    quantity: int
    amount_cents: int

    def __post_init__(self) -> None:
        if self.amount_cents < 0:
            raise OrderConflict
        if self.reason == "discount":
            if not self.amount_cents or self.quantity or self.line_id is not None:
                raise OrderConflict
        elif self.reason != "cancel" or not self.line_id or self.quantity < 1:
            raise OrderConflict


def cancellation(line: SoldLine, adjustment: RefundRequest, available_cents: int) -> int:
    if adjustment.reason == "discount" or line.id != adjustment.line_id:
        return 0
    if adjustment.amount_cents != line.cancellation_value(adjustment.quantity, available_cents):
        raise OrderConflict
    return adjustment.quantity
