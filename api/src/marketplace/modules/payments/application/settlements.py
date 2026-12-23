"""Current exposure stays visible even on days without a transfer."""

from dataclasses import dataclass
from datetime import date
from typing import Literal, Protocol
from uuid import UUID

from ..domain.ledger import Balance
from ..domain.payouts import (
    Allocation,
    SettlementAction,
    SettlementMovement,
    SettlementTotals,
    daily,
)
from ..domain.reports import Period
from .reports import SalesReport

type Identity = tuple[str, str, str]
type SettlementIssue = Literal[
    "dispute",
    "blocked",
    "pending",
    "excess",
    "delivery",
    "shipping_refund",
    "movement_mismatch",
    "missing_payout",
    "payout_mismatch",
]


@dataclass(frozen=True, slots=True)
class SettlementInstruction:
    action: SettlementAction
    amount_cents: int
    revision: str


@dataclass(frozen=True, slots=True)
class SettlementReceipt:
    order_id: UUID
    operation: UUID
    action: SettlementAction
    amount_cents: int
    replay: bool


@dataclass(frozen=True, slots=True)
class SettlementRow:
    order_id: UUID
    source: Literal["direct", "team"]
    revision: str
    delivered: bool
    captured_cents: int
    pending_cents: int
    disputed_cents: int
    excess_cents: int
    refunded_cents: int
    commission_cents: int
    seller_cents: int
    transferred_cents: int
    held_cents: int
    confirm_cents: int
    reverse_cents: int
    owner: str
    issues: tuple[SettlementIssue, ...]
    actions: tuple[SettlementInstruction, ...]
    movements: tuple[SettlementMovement, ...]
    shipping_refund_cents: int | None = None


@dataclass(frozen=True, slots=True)
class SettlementReport:
    day: date
    currency: Literal["BRL"]
    daily: SettlementTotals
    rows: tuple[SettlementRow, ...]


@dataclass(frozen=True, slots=True)
class Position:
    order: UUID
    source: Literal["direct", "team"]
    revision: str
    balance: Balance
    transferred: int
    delivered: bool
    blocked: bool
    mismatch: bool
    publisher: bool
    movements: tuple[SettlementMovement, ...]
    cancelled_shipping: int | None = None

    def project(self) -> SettlementRow:
        book = self.balance
        # No physical delivery remains. The customer's residual includes the
        # platform fee and excludes any previous discount or pending claim.
        freight = self.cancelled_shipping if self.source == "direct" else None
        due = min(freight, book.available) if freight is not None else None
        delivered = self.delivered and freight is None
        funds = Allocation(book, self.transferred, delivered, self.blocked, self.mismatch)
        issues: list[SettlementIssue] = []
        actions: list[SettlementInstruction] = []
        if book.disputed:
            issues.append("dispute")
        if self.blocked:
            issues.append("blocked")
        if self.mismatch:
            issues.append("movement_mismatch")
        if book.pending:
            issues.append("pending")
        if book.excess:
            issues.append("excess")
        if due:
            issues.append("shipping_refund")
        if freight is None and not delivered and book.seller:
            issues.append("delivery")
        if funds.confirm:
            issues.append("missing_payout")
            actions.append(SettlementInstruction("confirm", funds.confirm, self.revision))
        if funds.reverse:
            issues.append("payout_mismatch")
            actions.append(SettlementInstruction("reverse", funds.reverse, self.revision))
        if self.publisher:
            if book.disputed:
                actions.append(
                    SettlementInstruction("release_dispute", book.disputed, self.revision)
                )
            elif book.net > book.excess and not any(m.kind == "dispute" for m in self.movements):
                actions.append(
                    SettlementInstruction("dispute", book.net - book.excess, self.revision)
                )
        return SettlementRow(
            self.order,
            self.source,
            self.revision,
            delivered,
            book.captured,
            book.pending,
            book.disputed,
            book.excess,
            book.refunded,
            book.commission,
            book.seller,
            self.transferred,
            funds.held,
            funds.confirm,
            funds.reverse,
            "financeiro",
            tuple(issues),
            tuple(actions),
            self.movements,
            due,
        )


def report(day: date, items: tuple[Position, ...]) -> SettlementReport:
    rows = tuple(item.project() for item in items)
    per_order = [daily(row.movements, day) for row in rows]
    sums = SettlementTotals(
        sum(t.captured_cents for t in per_order),
        sum(t.refunded_cents for t in per_order),
        sum(t.commission_cents for t in per_order),
        sum(t.seller_cents for t in per_order),
        sum(t.transferred_cents for t in per_order),
    )
    return SettlementReport(day, "BRL", sums, rows)


class SettlementService(Protocol):
    def sales(
        self, identity: Identity, period: Period, key: UUID | None, expected: str | None
    ) -> SalesReport: ...

    def read(self, identity: Identity, day: date) -> SettlementReport: ...
    def record(
        self, identity: Identity, order: UUID, key: UUID, event: SettlementInstruction
    ) -> SettlementReceipt: ...
