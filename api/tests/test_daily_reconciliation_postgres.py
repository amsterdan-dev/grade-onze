"""Date provider movements by confirmation, without losing the previous day's alert."""

from datetime import date, timedelta
from typing import Literal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Connection, text

from marketplace.bootstrap.database import database
from marketplace.modules.payments.public import Finance, daily_report

pytestmark = pytest.mark.integration


def at(db: Connection, instant: str) -> None:
    db.execute(text("SELECT set_config('test.notice_clock',:instant,true)"), {"instant": instant})


@pytest.mark.parametrize("action", ["reconcile", "refund"])
def test_refund_confirmation_after_midnight_closes_only_on_its_utc_day(
    action: Literal["reconcile", "refund"],
) -> None:
    shop, owner = UUID(int=2), UUID(int=101)
    order, claim = uuid4(), uuid4()
    opening = date(2098, 12, 31)
    day = opening + timedelta(days=1)
    # Use the real payment protocol. Only the two insert clocks change in this
    # transaction. Connection.close rolls back the defaults and the whole order.
    with database("grade_schema", "MIGRATION_PASSWORD").connect() as db:
        db.execute(text("SET LOCAL lock_timeout='5s'"))
        db.execute(text("SET LOCAL TIME ZONE 'America/Sao_Paulo'"))
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(shop)})
        db.execute(
            text("""
                ALTER TABLE payment_events ALTER COLUMN received_at
                SET DEFAULT current_setting('test.notice_clock')::timestamptz
            """)
        )
        db.execute(
            text("""
                ALTER TABLE payment_movements ALTER COLUMN recorded_at
                SET DEFAULT current_setting('test.notice_clock')::timestamptz
            """)
        )
        at(db, "2098-12-31T23:59:58Z")
        finance = Finance(db, shop)
        finance.open(order, 10_000, owner)
        finance.simulate(order, "issue", uuid4())
        finance.simulate(order, "capture", uuid4())
        finance.adjust(order, claim, 3333, "discount")
        at(db, "2098-12-31T23:59:59Z")
        finance.simulate(order, "refund_timeout", uuid4(), claim)
        pending = daily_report(db, shop, opening)
        assert {case.reason for case in pending.cases} >= {"movement_mismatch", "refund_mismatch"}
        assert pending.orders == 1
        assert pending.seller_cents == 9500
        assert pending.captured_cents == 10_000
        assert pending.refunded_cents == 0
        assert pending.commission_cents == 500

        at(db, "2099-01-01T00:00:00Z")
        paid = finance.simulate(order, action, uuid4(), claim)
        assert paid.refunded_cents == 3333
        assert paid.commission_cents == 333
        assert paid.seller_cents == 6334
        closed = daily_report(db, shop, day)
        assert closed.cases == ()
        assert closed.orders == 1
        assert closed.captured_cents == 0
        assert closed.refunded_cents == 3333
        assert closed.commission_cents == -167
        assert closed.seller_cents == -3166

        at(db, "2099-01-02T00:00:01Z")
        assert finance.simulate(order, "refund", uuid4(), claim) == paid
        assert daily_report(db, shop, opening) == pending
        assert daily_report(db, shop, day) == closed
        repeated = daily_report(db, shop, day + timedelta(days=1))
        assert repeated.cases == ()
        assert repeated.orders == 0
        assert repeated.refunded_cents == 0
