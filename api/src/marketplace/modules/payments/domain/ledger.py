"""Money on the payment provider's statement, in BRL cents."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal
from uuid import UUID

type PaymentStatus = Literal[
    "queued", "pending", "uncertain", "failed", "paid", "expired", "held", "resolution"
]
type RefundStatus = Literal["queued", "uncertain", "failed", "refunded"]
type AdjustmentReason = Literal["cancel", "discount", "excess", "undeliverable"]
type Simulation = Literal[
    "issue",
    "capture",
    "timeout",
    "expire",
    "refund",
    "fail_refund",
    "dispute",
    "excess",
    "reconcile",
    "release_dispute",
    "refund_timeout",
]


class FinanceConflict(Exception):
    """Reject the operation without disclosing another store's accounts."""


def positive(amount: int) -> None:
    if type(amount) is not int or not 0 < amount <= 9_007_199_254_740_991:
        raise FinanceConflict


def split_cents(total: int, parts: int) -> tuple[int, ...]:
    """Any residual cents go to the last installments, in reference order."""
    positive(total)
    positive(parts)
    if parts > total:
        raise FinanceConflict
    base, extra = divmod(total, parts)
    return (base,) * (parts - extra) + (base + 1,) * extra


def _commission(amount: int) -> int:
    return int((Decimal(amount) * Decimal("0.05")).quantize(Decimal(1), rounding=ROUND_HALF_UP))


@dataclass(frozen=True, slots=True)
class Balance:
    total: int
    captured: int
    refunded: int = 0
    pending: int = 0
    disputed: int = 0
    # The excess claim is separate from a refund on the commercial purchase.
    excess_refunded: int = 0

    @property
    def excess(self) -> int:
        return max(0, self.captured - self.total - self.excess_refunded)

    @property
    def available(self) -> int:
        return max(0, min(self.total, self.net - self.pending - self.disputed))

    def reserve(self, amount: int) -> None:
        positive(amount)
        if amount > self.available:
            raise FinanceConflict

    @property
    def net(self) -> int:
        return self.captured - self.refunded

    @property
    def commission(self) -> int:
        return _commission(self.net - self.excess)

    @property
    def reversed_commission(self) -> int:
        return _commission(min(self.captured, self.total)) - self.commission

    @property
    def seller(self) -> int:
        return self.net - self.excess - self.commission


@dataclass(frozen=True, slots=True)
class Refund:
    """A commercial request. Provider events cannot imply a quantity change."""

    id: UUID
    amount_cents: int
    reason: str
    line_id: UUID | None
    quantity: int

    def __post_init__(self) -> None:
        positive(self.amount_cents)
        if type(self.quantity) is not int:
            raise FinanceConflict
        if self.reason == "cancel" and self.line_id and self.quantity > 0:
            return
        if self.reason == "discount" and self.line_id is None and self.quantity == 0:
            return
        raise FinanceConflict


@dataclass(frozen=True, slots=True)
class Adjustment:
    id: UUID
    reason: AdjustmentReason
    line_id: UUID | None
    quantity: int
    amount_cents: int
    attempt_id: UUID
    status: RefundStatus


@dataclass(frozen=True, slots=True)
class Statement:
    order_id: UUID
    attempt_id: UUID
    status: PaymentStatus
    total_cents: int
    captured_cents: int
    refunded_cents: int
    pending_cents: int
    disputed_cents: int
    available_cents: int
    excess_cents: int
    commission_cents: int
    net_cents: int
    seller_cents: int
    adjustments: tuple[Adjustment, ...]
    currency: Literal["BRL"] = "BRL"

    def adjustment(self, key: UUID) -> Adjustment:
        for request in self.adjustments:
            if request.id == key:
                return request
        raise FinanceConflict


@dataclass(frozen=True, slots=True)
class Reconciliation:
    """Compare each order before adding it to a seller's settlement batch."""

    book: Balance
    captured: int
    refunded: int

    def reconcile(self, payout: int | None) -> tuple[str, ...]:
        issues: list[str] = []
        if self.captured != self.book.captured:
            issues.append("capture_mismatch")
        if self.refunded != self.book.refunded:
            issues.append("refund_mismatch")
        if payout is None and self.book.seller:
            issues.append("missing_payout")
        elif (payout or 0) != self.book.seller:
            issues.append("payout_mismatch")
        return tuple(issues)
