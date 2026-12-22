"""Collaborators share a connection, never a commit or an internal repository."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import cast
from uuid import UUID

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import DBAPIError

from marketplace.modules.commerce.public import (
    BuyerDenied,
    CartAcceptance,
    Event,
    Identity,
    Mode,
    OrderConflict,
    RefundRequest,
    SaleDesk,
    Sales,
    SnapshotChanged,
)
from marketplace.modules.inventory.public import Stock
from marketplace.modules.payments.public import Finance, FinanceConflict, Simulation, Statement
from marketplace.modules.platform.public import StoreAccess


class Charges:
    def __init__(self, finance: Finance) -> None:
        self.finance = finance

    def open(self, order_id: UUID, total_cents: int, actor: UUID) -> Statement:
        return self.finance.open(order_id, total_cents, actor)

    def read(self, order_id: UUID) -> Statement:
        return self.finance.read(order_id)

    def adjust(self, order_id: UUID, key: UUID, command: RefundRequest) -> None:
        self.finance.adjust(
            order_id, key, command.amount_cents, command.reason, command.line_id, command.quantity
        )

    def process(self, order_id: UUID, key: UUID, event: Event) -> None:
        if event.action == "retry":
            if not event.adjustment_id:
                raise FinanceConflict
            self.finance.retry(order_id, event.adjustment_id)
        else:
            self.finance.simulate(
                order_id, cast(Simulation, event.action), key, event.adjustment_id
            )


class StoreOrders:
    def __init__(
        self,
        engine: Engine,
        access: StoreAccess,
        orders: Callable[[Connection, UUID, UUID, bool], Sales],
        carts: Callable[[Connection, UUID], CartAcceptance],
    ) -> None:
        self.engine = engine
        self.access = access
        self.orders = orders
        self.carts = carts

    @contextmanager
    def transaction(
        self, host: str, user: Identity, office: bool, mode: Mode
    ) -> Iterator[SaleDesk]:
        try:
            with self.engine.begin() as db:
                if mode == "snapshot":
                    # Order, reservation and statement must describe the same instant.
                    db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
                db.execute(text("SET LOCAL statement_timeout='5s'"))
                shop, actor = self.access.resolve(db, host, (user.token, user.csrf))
                if not actor:
                    raise BuyerDenied
                yield SaleDesk(
                    actor,
                    self.carts(db, shop),
                    self.orders(db, shop, actor, office),
                    Stock(db, shop),
                    Charges(Finance(db, shop)),
                )
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) == "40001":
                if mode == "snapshot":
                    raise SnapshotChanged from exc
                raise OrderConflict from exc
            raise
