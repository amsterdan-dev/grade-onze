from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from ..domain.ledger import (
    Adjustment,
    Balance,
    FinanceConflict,
    PaymentStatus,
    Refund,
    Simulation,
    Statement,
    positive,
)


@dataclass(frozen=True, slots=True)
class Book:
    account: UUID
    order_id: UUID
    attempt_id: UUID
    status: PaymentStatus
    balance: Balance
    adjustments: tuple[Adjustment, ...]

    def statement(self) -> Statement:
        balance = self.balance
        return Statement(
            order_id=self.order_id,
            attempt_id=self.attempt_id,
            status=self.status,
            total_cents=balance.total,
            captured_cents=balance.captured,
            refunded_cents=balance.refunded,
            pending_cents=balance.pending,
            disputed_cents=balance.disputed,
            available_cents=balance.available,
            excess_cents=balance.excess,
            commission_cents=balance.commission,
            net_cents=balance.net,
            seller_cents=balance.seller,
            adjustments=self.adjustments,
        )


@dataclass(frozen=True, slots=True)
class Notice:
    account: UUID
    attempt_id: UUID
    action: Simulation
    amount: int
    event_id: UUID
    movement_id: UUID


type Signed = tuple[bytes, bytes]


class LocalBank(Protocol):
    def delivery(
        self, account: UUID, attempt: UUID, action: Simulation, amount: int, event_id: UUID
    ) -> Signed: ...

    def verify(self, packet: Signed) -> Notice: ...


class Journal(Protocol):
    def open(self, order: UUID, amount: int, actor: UUID) -> None: ...
    def read(self, order: UUID) -> Book: ...
    def reserve(self, order: UUID, request: Refund) -> None: ...
    def retry(self, order: UUID, claim: UUID) -> None: ...
    def suspend(self, order: UUID, security: bool) -> None: ...
    def apply(self, order: UUID, adjustment: UUID | None, notice: Notice) -> None: ...


class Payments:
    def __init__(self, journal: Journal, bank: LocalBank) -> None:
        self._journal = journal
        self._bank = bank

    def open(self, order_id: UUID, total_cents: int, actor: UUID) -> Statement:
        positive(total_cents)
        self._journal.open(order_id, total_cents, actor)
        return self.read(order_id)

    def read(self, order_id: UUID) -> Statement:
        return self._journal.read(order_id).statement()

    def adjust(
        self,
        order_id: UUID,
        adjustment_id: UUID,
        amount_cents: int,
        reason: str,
        line_id: UUID | None = None,
        quantity: int = 0,
    ) -> Statement:
        request = Refund(adjustment_id, amount_cents, reason, line_id, quantity)
        # The database rechecks the credit after locking the order. Replays must
        # pass the same authorization and recover the original obligation.
        self._journal.reserve(order_id, request)
        return self.read(order_id)

    def retry(self, order_id: UUID, adjustment_id: UUID) -> Statement:
        self._journal.retry(order_id, adjustment_id)
        return self.read(order_id)

    def suspend(self, order_id: UUID, security: bool) -> Statement:
        self._journal.suspend(order_id, security)
        return self.read(order_id)

    def simulate(
        self,
        order_id: UUID,
        action: Simulation,
        event_id: UUID,
        adjustment_id: UUID | None = None,
    ) -> Statement:
        """Explicit laboratory command, only after the purchase transaction commits."""
        book = self._journal.read(order_id)
        attempt = book.attempt_id
        amount = book.balance.total
        if adjustment_id is not None:
            if action not in {"refund", "fail_refund", "refund_timeout", "reconcile"}:
                raise FinanceConflict
            claim = book.statement().adjustment(adjustment_id)
            attempt = claim.attempt_id
            amount = claim.amount_cents
        elif action in {"refund", "fail_refund", "refund_timeout"}:
            raise FinanceConflict
        elif action in {"dispute", "release_dispute"}:
            amount = book.balance.disputed or book.balance.net - book.balance.excess

        packet = self._bank.delivery(book.account, attempt, action, amount, event_id)
        notice = self._bank.verify(packet)
        if notice.account != book.account or notice.attempt_id != attempt:
            raise FinanceConflict
        self._journal.apply(order_id, adjustment_id, notice)
        return self.read(order_id)
