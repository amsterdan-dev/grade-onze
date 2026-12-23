"""Sales, campaign and delivery decisions share the same payment lock."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from uuid import UUID

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import DBAPIError

from marketplace.modules.payments.public import (
    Finance,
    FinanceConflict,
    Identity,
    PayoutJournal,
    Period,
    SalesJournal,
    SalesReport,
    SettlementDenied,
    SettlementInstruction,
    SettlementReceipt,
    SettlementReport,
)
from marketplace.modules.platform.public import StoreAccess


class StoreSettlements:
    def __init__(self, engine: Engine, access: StoreAccess) -> None:
        self.engine = engine
        self.access = access

    @contextmanager
    def transaction(self, user: Identity) -> Iterator[tuple[Connection, UUID]]:
        try:
            with self.engine.begin() as db:
                db.execute(text("SET LOCAL statement_timeout='5s'"))
                db.execute(text("SET LOCAL TIME ZONE 'UTC'"))
                host, token, csrf = user
                shop, actor = self.access.resolve(db, host, (token, csrf))
                if not actor:
                    raise SettlementDenied
                yield db, shop
        except DBAPIError as exc:
            code = getattr(exc.orig, "sqlstate", None)
            if code == "42501":
                raise SettlementDenied from exc
            if code in ("23505", "23514", "40001", "40P01", "55P03"):
                raise FinanceConflict from exc
            raise

    def read(self, identity: Identity, day: date) -> SettlementReport:
        # Authentication refreshes last_seen on the session. Under READ COMMITTED
        # concurrent tabs serialize on that row. The ledger is read afterwards
        # by one SELECT with stable projections, including all movements.
        with self.transaction(identity) as (db, shop):
            return PayoutJournal(db, shop).read(day)

    def sales(
        self, identity: Identity, period: Period, key: UUID | None, expected: str | None
    ) -> SalesReport:
        with self.transaction(identity) as (db, shop):
            return SalesJournal(db, shop).read(identity[0], period, key, expected)

    def record(
        self, identity: Identity, order: UUID, key: UUID, event: SettlementInstruction
    ) -> SettlementReceipt:
        with self.transaction(identity) as (db, shop):
            receipt = PayoutJournal(db, shop).record(order, key, event)
            if not receipt.replay and event.action in ("dispute", "release_dispute"):
                Finance(db, shop).simulate(order, event.action, key)
            return receipt
