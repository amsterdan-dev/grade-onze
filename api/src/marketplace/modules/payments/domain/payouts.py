"""The platform fee accrues on confirmed net receipts, never on an excess."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID

from .ledger import Balance

type SettlementAction = Literal["confirm", "reverse", "dispute", "release_dispute"]
type SettlementKind = Literal[
    "capture",
    "excess",
    "refund",
    "excess_return",
    "dispute",
    "release_dispute",
    "confirm",
    "reverse",
]


class SettlementDenied(Exception):
    """The store did not authorize this financial operator."""


@dataclass(frozen=True, slots=True)
class Allocation:
    balance: Balance
    transferred: int
    delivered: bool
    suspended: bool = False
    difference: bool = False

    @property
    def frozen(self) -> bool:
        return bool(
            self.suspended or self.difference or self.balance.pending or self.balance.excess
        )

    @property
    def confirm(self) -> int:
        if self.frozen or self.balance.disputed or not self.delivered:
            return 0
        return max(0, self.balance.seller - self.transferred)

    @property
    def reverse(self) -> int:
        if self.frozen:
            return 0
        target = 0 if self.balance.disputed else self.balance.seller
        return max(0, self.transferred - target)

    @property
    def held(self) -> int:
        return max(0, self.balance.seller - self.transferred - self.confirm)


@dataclass(frozen=True, slots=True)
class SettlementMovement:
    reference: UUID
    at: datetime
    kind: SettlementKind
    cents: int
    actor: UUID | None = None


@dataclass(frozen=True, slots=True)
class SettlementTotals:
    captured_cents: int
    refunded_cents: int
    commission_cents: int
    seller_cents: int
    transferred_cents: int


def daily(movements: tuple[SettlementMovement, ...], day: date) -> SettlementTotals:
    return between(movements, day, day)


def between(movements: tuple[SettlementMovement, ...], start: date, end: date) -> SettlementTotals:
    """Use cumulative balances at both period boundaries to retain rounding cents."""
    opening = closing = captured = refunded = sent = 0
    for row in movements:
        when = row.at.astimezone(UTC).date()
        if when > end:
            continue
        if row.kind in {"capture", "refund"}:
            value = row.cents if row.kind == "capture" else -row.cents
            closing += value
            if when < start:
                opening += value
        if when >= start:
            if row.kind in {"capture", "excess"}:
                captured += row.cents
            elif row.kind in {"refund", "excess_return"}:
                refunded += row.cents
            elif row.kind in {"confirm", "reverse"}:
                sent += row.cents if row.kind == "confirm" else -row.cents
    before, after = Balance(opening, opening), Balance(closing, closing)
    return SettlementTotals(
        captured, refunded, after.commission - before.commission, after.seller - before.seller, sent
    )
