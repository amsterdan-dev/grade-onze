"""A reviewed cart and a money obligation commit together, before any bank call."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID, uuid4, uuid5

from ..domain.cart import Basket
from ..domain.order import (
    LineValue,
    OrderConflict,
    RefundRequest,
    SoldLine,
    allocate,
    cancellation,
)
from .purchases import Identity

type Scope = Literal["personal", "store"]
type Destination = Literal["centro", "litoral"]
type Verb = Literal["checkout", "adjust", "event"]


class SnapshotChanged(Exception):
    """The whole read transaction has to start again."""


class MissingOrder(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Review:
    intent: UUID
    revision: int
    total_cents: int
    destination: Destination | None


@dataclass(frozen=True, slots=True)
class Event:
    action: str
    adjustment_id: UUID | None

    @property
    def office(self) -> bool:
        return (
            self.action
            in {
                "refund",
                "retry",
                "fail_refund",
                "refund_timeout",
                "dispute",
                "release_dispute",
                "excess",
            }
            or self.adjustment_id is not None
        )


@dataclass(frozen=True, slots=True)
class Operation:
    verb: Verb
    key: UUID
    order_id: UUID | None
    body: Review | Event | RefundRequest


@dataclass(frozen=True, slots=True)
class Order:
    id: UUID
    review: Review
    cart: Basket
    lines: tuple[SoldLine, ...]
    placed_at: datetime
    expires_at: datetime
    reservation: Literal["reserved", "committed", "released"]


class Balance(Protocol):
    @property
    def status(self) -> str: ...
    @property
    def available_cents(self) -> int: ...


@dataclass(frozen=True, slots=True)
class Receipt:
    sale: Order
    payment: Balance


@dataclass(frozen=True, slots=True)
class History:
    items: list[Receipt]
    next_after: UUID | None


class Accounts(Protocol):
    def open(self, order_id: UUID, total_cents: int, actor: UUID) -> Balance: ...
    def read(self, order_id: UUID) -> Balance: ...
    def adjust(self, order_id: UUID, key: UUID, command: RefundRequest) -> None: ...
    def process(self, order_id: UUID, key: UUID, event: Event) -> None: ...


class Reservations(Protocol):
    def reserve(self, actor: UUID, order_id: UUID) -> None: ...


class Sales(Protocol):
    def now(self) -> datetime: ...
    def replay(self, op: Operation) -> UUID | None: ...
    def remember(self, op: Operation, order_id: UUID) -> None: ...
    def confirm(
        self, order_id: UUID, review: Review, cart: Basket, lines: tuple[SoldLine, ...]
    ) -> None: ...
    def cancel(self, order_id: UUID, line_id: UUID, units: int, key: UUID) -> None: ...
    def find(
        self,
        *,
        order_id: UUID | None = None,
        intent: UUID | None = None,
        after: UUID | None = None,
        lock: bool = False,
    ) -> list[Order]: ...


class Acceptance(Protocol):
    def lock(self, actor: UUID) -> Basket: ...
    def convert(self, actor: UUID, intent: UUID, revision: int) -> Basket: ...


@dataclass(frozen=True, slots=True)
class SaleDesk:
    actor: UUID
    carts: Acceptance
    orders: Sales
    stock: Reservations
    accounts: Accounts

    def receipt(self, order_id: UUID, *, lock: bool = False) -> Receipt:
        rows = self.orders.find(order_id=order_id, lock=lock)
        if not rows:
            raise MissingOrder
        return Receipt(rows[0], self.accounts.read(order_id))


type Mode = Literal["snapshot", "command"]
type Transaction = Callable[[str, Identity, bool, Mode], AbstractContextManager[SaleDesk]]


class DirectSales:
    def __init__(self, transaction: Transaction) -> None:
        self.transaction = transaction

    def _snapshot[T](
        self, host: str, user: Identity, scope: Scope, read: Callable[[SaleDesk], T]
    ) -> T:
        # Each private request refreshes the session. Two tabs can therefore
        # conflict even on GET. Never repeat a checkout or a payment command.
        for _ in range(3):
            try:
                with self.transaction(host, user, scope == "store", "snapshot") as desk:
                    return read(desk)
            except SnapshotChanged:
                continue
        raise OrderConflict

    def history(
        self, host: str, user: Identity, scope: Scope, intent: UUID | None, after: UUID | None
    ) -> History:
        def page(desk: SaleDesk) -> History:
            rows = desk.orders.find(intent=intent, after=after)
            return History(
                [Receipt(row, desk.accounts.read(row.id)) for row in rows[:12]],
                rows[11].id if len(rows) > 12 else None,
            )

        return self._snapshot(host, user, scope, page)

    def get(self, host: str, user: Identity, scope: Scope, order_id: UUID) -> Receipt:
        return self._snapshot(host, user, scope, lambda desk: desk.receipt(order_id))

    def place(self, host: str, user: Identity, key: UUID, review: Review) -> Receipt:
        with self.transaction(host, user, False, "command") as desk:
            op = Operation("checkout", key, None, review)
            prior = desk.orders.replay(op)
            if prior:
                return desk.receipt(prior)
            # Shared between tabs with different HTTP keys. Check for the winner
            # only after acquiring the buyer's cart lock.
            desk.carts.lock(desk.actor)
            placed = desk.orders.find(intent=review.intent)
            if placed:
                if placed[0].review != review:
                    raise OrderConflict
                order_id = placed[0].id
            else:
                cart = desk.carts.convert(desk.actor, review.intent, review.revision)
                if cart.total_cents != review.total_cents or (
                    (cart.delivery == "shipping") != (review.destination is not None)
                ):
                    raise OrderConflict
                lines = allocate(
                    tuple(
                        LineValue(line.id, line.quantity, line.unit_cents) for line in cart.lines
                    ),
                    cart.discount_cents,
                )
                order_id = uuid4()
                desk.orders.confirm(order_id, review, cart, lines)
                desk.stock.reserve(desk.actor, order_id)
                if cart.valid_until and cart.valid_until <= desk.orders.now():
                    raise OrderConflict
                desk.accounts.open(order_id, cart.total_cents, desk.actor)
            desk.orders.remember(op, order_id)
            return desk.receipt(order_id)

    def adjust(
        self, host: str, user: Identity, key: UUID, order_id: UUID, command: RefundRequest
    ) -> Receipt:
        with self.transaction(host, user, True, "command") as desk:
            op = Operation("adjust", key, order_id, command)
            if desk.orders.replay(op):
                return desk.receipt(order_id)
            receipt = desk.receipt(order_id, lock=True)
            if receipt.payment.status != "paid":
                raise OrderConflict
            if command.line_id:
                line = next(
                    (line for line in receipt.sale.lines if line.id == command.line_id), None
                )
                if not line:
                    raise OrderConflict
                units = cancellation(line, command, receipt.payment.available_cents)
                desk.orders.cancel(order_id, line.id, units, key)
            if command.amount_cents:
                desk.accounts.adjust(order_id, key, command)
            # A dispute may have won the payment lock while cancelling the units.
            # Recheck even when no new financial adjustment was needed.
            result = desk.receipt(order_id)
            if result.payment.status != "paid":
                raise OrderConflict
            desk.orders.remember(op, order_id)
            return result

    def event(self, host: str, user: Identity, key: UUID, order_id: UUID, event: Event) -> Receipt:
        with self.transaction(host, user, event.office, "command") as desk:
            op = Operation("event", key, order_id, event)
            if desk.orders.replay(op):
                return desk.receipt(order_id)
            current = desk.receipt(order_id, lock=True)
            if current.sale.expires_at <= desk.orders.now() and current.payment.status in {
                "queued",
                "pending",
                "uncertain",
            }:
                desk.accounts.process(order_id, uuid5(order_id, "expiry"), Event("expire", None))
                if event.action in {"issue", "timeout", "expire", "reconcile"}:
                    desk.orders.remember(op, order_id)
                    return desk.receipt(order_id)
            desk.accounts.process(order_id, key, event)
            desk.orders.remember(op, order_id)
            return desk.receipt(order_id)
