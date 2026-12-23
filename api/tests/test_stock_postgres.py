"""Stock contention and settlement with isolated local orders and genuine store sessions."""

import json
from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from threading import Barrier
from time import monotonic, sleep
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from marketplace.bootstrap.api import app, engine
from marketplace.bootstrap.database import database
from marketplace.modules.inventory.public import Stock, StockConflict
from marketplace.modules.payments.public import Finance
from marketplace.modules.platform.infrastructure.postgres import digest
from marketplace.modules.platform.tests.test_stores_http import AURORA, login

pytestmark = pytest.mark.integration
schema = database("grade_schema", "MIGRATION_PASSWORD")
shop = UUID(int=1)
actor = UUID(int=101)
sku = "ORLA-27-VD"
fit = "GG"


def proof() -> str:
    with TestClient(app, base_url=AURORA) as client:
        login(client)
        return digest(client.cookies["__Host-grade"])


def context(db: Connection, session: str = "") -> None:
    db.execute(
        text("""
            SELECT set_config('app.store_id',:shop,true),
                 set_config('app.purchase_session',:session,true)
        """),
        {"shop": str(shop), "session": session},
    )


def insert(db: Connection, order: UUID, quantities: list[int]) -> UUID:
    lines = [
        {"id": str(uuid4()), "quantity": count, "sku": sku, "size": fit} for count in quantities
    ]
    db.execute(
        text("""
            INSERT INTO direct_orders(store_id,id,actor,intent,revision,details)
            VALUES(:shop,:order_id,:actor,:intent,1,CAST(:details AS jsonb))
        """),
        {
            "shop": shop,
            "order_id": order,
            "actor": actor,
            "intent": uuid4(),
            "details": json.dumps({"total_cents": 10_000, "lines": lines}),
        },
    )
    return UUID(str(lines[0]["id"]))


def free(db: Connection) -> int:
    units: int = db.scalar(
        text("SELECT stock_free(:shop,:sku,:fit)"), {"shop": shop, "sku": sku, "fit": fit}
    )
    return units


def state(db: Connection, order: UUID) -> str:
    result: str = db.scalar(text("SELECT stock_state(:shop,:ord)"), {"shop": shop, "ord": order})
    return result


def test_final_thirty_units_have_one_winner_and_the_size_leaves_the_shelf() -> None:
    sessions = (proof(), proof())
    orders = (uuid4(), uuid4())
    race = Barrier(2)

    def reserve(index: int) -> bool:
        with engine.begin() as db:
            context(db, sessions[index])
            race.wait(timeout=10)
            try:
                Stock(db, shop).reserve(actor, orders[index])
            except StockConflict:
                return False
            return True

    try:
        with schema.begin() as db:
            context(db)
            assert free(db) == 30
            for ref in orders:
                insert(db, ref, [10, 10, 10])
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(reserve, range(2)))
        assert sorted(results) == [False, True]
        with schema.begin() as db:
            context(db)
            assert free(db) == 0
        with TestClient(app, base_url=AURORA) as client:
            params = {"q": "ORLA-27", "color": "green", "size": fit}
            page = client.get("/api/shop", params=params).json()
            assert not any(item["sku"] == "ORLA-27" for item in page["items"])
    finally:
        with schema.begin() as db:
            context(db)
            for ref in orders:
                db.execute(text("DELETE FROM stock_allocations WHERE order_id=:id"), {"id": ref})
                db.execute(text("DELETE FROM support_numbers WHERE order_id=:id"), {"id": ref})
                db.execute(text("DELETE FROM direct_orders WHERE id=:id"), {"id": ref})


def test_capture_does_not_subtract_twice_and_cancellation_frees_only_its_line() -> None:
    # Closing the connection rolls back the order, the ledger and stock as one.
    with schema.connect() as db:
        context(db, proof())
        original = free(db)
        order = uuid4()
        line = insert(db, order, [2, 1])
        service = Stock(db, shop)
        service.reserve(actor, order)
        service.reserve(actor, order)
        assert state(db, order) == "reserved"
        assert free(db) == original - 3
        finance = Finance(db, shop)
        finance.open(order, 10_000, actor)
        finance.simulate(order, "issue", uuid4())
        finance.simulate(order, "capture", uuid4())
        assert state(db, order) == "committed"
        assert free(db) == original - 3
        db.execute(
            text("INSERT INTO direct_cancellations VALUES(:shop,:ord,:line,1,:op)"),
            {"shop": shop, "ord": order, "line": line, "op": uuid4()},
        )
        assert state(db, order) == "committed"
        assert free(db) == original - 2


@pytest.mark.parametrize("reason", ["deadline", "expired", "suspended"])
def test_a_late_capture_never_reacquires_a_released_unit(reason: str) -> None:
    with schema.connect() as db:
        context(db, proof())
        original = free(db)
        order = uuid4()
        insert(db, order, [1])
        Stock(db, shop).reserve(actor, order)
        finance = Finance(db, shop)
        finance.open(order, 10_000, actor)
        finance.simulate(order, "issue", uuid4())
        if reason == "deadline":
            db.execute(
                text("""
                    UPDATE direct_orders SET created_at=clock_timestamp()-interval '16 minutes',
                            expires_at=clock_timestamp()-interval '1 minute'
                    WHERE id=:id
                """),
                {"id": order},
            )
            assert free(db) == original
            assert state(db, order) == "released"
        elif reason == "expired":
            finance.simulate(order, "expire", uuid4())
            assert free(db) == original
        else:
            assert db.scalar(
                text("SELECT payment_suspend(:shop,:ord,true)"), {"shop": shop, "ord": order}
            )
        resolved = finance.simulate(order, "capture", uuid4())
        assert resolved.status == "resolution"
        assert resolved.pending_cents == 10_000
        assert state(db, order) == "released"
        assert free(db) == original


def test_capture_waiting_for_the_bin_rechecks_the_deadline_under_lock() -> None:
    order = uuid4()
    waiter: Queue[int] = Queue()

    def capture() -> tuple[str, int, str]:
        with schema.connect() as db:
            context(db)
            finance = Finance(db, shop)
            finance.open(order, 10_000, actor)
            finance.simulate(order, "issue", uuid4())
            waiter.put(db.execute(text("SELECT pg_backend_pid()")).scalar_one())
            result = finance.simulate(order, "capture", uuid4())
            return result.status, result.pending_cents, state(db, order)

    try:
        with schema.begin() as db:
            context(db, proof())
            insert(db, order, [1])
            Stock(db, shop).reserve(actor, order)
        with ThreadPoolExecutor(1) as pool:
            with schema.begin() as db:
                context(db)
                db.execute(
                    text("""
                        SELECT stock_lock(store_id,details->'lines')
                        FROM direct_orders WHERE id=:ord
                    """),
                    {"ord": order},
                )
                result = pool.submit(capture)
                pid = waiter.get(timeout=10)
                limit = monotonic() + 10
                while not db.scalar(
                    text("SELECT pg_backend_pid()=ANY(pg_blocking_pids(:pid))"), {"pid": pid}
                ):
                    if monotonic() > limit or result.done():
                        pytest.fail("The capture did not wait for the inventory lock")
                    sleep(0.01)
                # Advance the fixture's deadline only once the wait is observable.
                db.execute(
                    text("""
                        UPDATE direct_orders SET created_at=clock_timestamp()-interval '16 minutes',
                            expires_at=clock_timestamp()-interval '1 minute' WHERE id=:ord
                    """),
                    {"ord": order},
                )
            assert result.result(timeout=10) == ("resolution", 10_000, "released")
    finally:
        with schema.begin() as db:
            context(db)
            db.execute(text("DELETE FROM stock_allocations WHERE order_id=:id"), {"id": order})
            db.execute(text("DELETE FROM support_numbers WHERE order_id=:id"), {"id": order})
            db.execute(text("DELETE FROM direct_orders WHERE id=:id"), {"id": order})


def test_stock_cannot_be_reserved_with_just_a_known_shop_and_actor() -> None:
    with schema.connect() as db:
        context(db)
        order = uuid4()
        insert(db, order, [1])
        with pytest.raises(StockConflict):
            Stock(db, shop).reserve(actor, order)
    with engine.connect() as db:
        assert not db.scalar(
            text("SELECT has_table_privilege(current_user,'stock_allocations','SELECT,UPDATE')")
        )
        for function in ("stock_free(uuid,text,text)", "stock_state(uuid,uuid)"):
            assert not db.scalar(
                text("SELECT has_function_privilege(current_user,:signature,'EXECUTE')"),
                {"signature": function},
            )
