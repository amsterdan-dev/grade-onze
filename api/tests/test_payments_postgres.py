"""PostgreSQL exercises for the payment book on fictitious stores only."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Barrier
from typing import Literal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from marketplace.bootstrap.database import database
from marketplace.modules.payments.public import Finance, FinanceConflict, Statement

pytestmark = pytest.mark.integration
schema = database("grade_schema", "MIGRATION_PASSWORD")
aurora = UUID(int=1)
mare = UUID(int=2)
owner = UUID(int=101)


@contextmanager
def ledger(shop: UUID = aurora) -> Iterator[Finance]:
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:shop,true)"), {"shop": str(shop)})
        yield Finance(db, shop)


def payment(order: UUID, amount: int = 10_000) -> Statement:
    with ledger() as finance:
        return finance.open(order, amount, owner)


def captured(order: UUID, amount: int = 10_000) -> Statement:
    payment(order, amount)
    with ledger() as finance:
        issued = finance.simulate(order, "issue", uuid4())
        assert issued.status == "pending"
    with ledger() as finance:
        return finance.simulate(order, "capture", uuid4())


def test_b1_one_attempt_timeout_and_duplicate_notifications_cannot_bill_twice() -> None:
    order = uuid4()
    race = Barrier(2)

    def compete() -> UUID:
        race.wait(timeout=10)
        return payment(order).attempt_id

    with ThreadPoolExecutor(2) as pool:
        first, second = [pool.submit(compete) for _ in range(2)]
        assert first.result() == second.result()
    with ledger() as finance:
        result = finance.simulate(order, "timeout", uuid4())
        assert result.status == "uncertain"
        assert finance.open(order, 10_000, owner).attempt_id == result.attempt_id
        with pytest.raises(FinanceConflict):
            finance.open(order, 10_001, owner)
    with ledger() as finance:
        assert finance.simulate(order, "reconcile", uuid4()).status == "pending"
    event = uuid4()
    with ledger() as finance:
        captured_once = finance.simulate(order, "capture", event)
        assert captured_once.captured_cents == 10_000
        assert captured_once.commission_cents == 500
        assert finance.simulate(order, "capture", event) == captured_once
        assert finance.simulate(order, "capture", uuid4()) == captured_once
        extra = finance.simulate(order, "excess", uuid4())
        assert extra.captured_cents == 20_000
        assert extra.excess_cents == 10_000
        assert extra.commission_cents == 500
        assert finance.simulate(order, "excess", uuid4()) == extra
    with ledger(mare) as other, pytest.raises(FinanceConflict):
        other.read(order)


def test_d1_two_refunds_compete_for_the_same_remaining_credit() -> None:
    order = uuid4()
    captured(order)
    race = Barrier(2)

    def compete() -> int:
        with ledger() as finance:
            current = finance.read(order)
            assert current.available_cents == 10_000
            race.wait(timeout=10)
            try:
                return finance.adjust(order, uuid4(), 7000, "discount").pending_cents
            except FinanceConflict:
                return 0

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(compete) for _ in range(2)]
        assert sorted(f.result() for f in futures) == [0, 7000]


def test_d4_failure_does_not_free_the_claim_and_retry_cannot_duplicate_it() -> None:
    order, claim, line = uuid4(), uuid4(), uuid4()
    captured(order)
    with ledger() as finance:
        issued = finance.adjust(order, claim, 7000, "cancel", line, 1)
        assert issued == finance.adjust(order, claim, 7000, "cancel", line, 1)
        with pytest.raises(FinanceConflict):
            finance.adjust(order, claim, 6999, "cancel", line, 1)
    with ledger() as finance:
        failed = finance.simulate(order, "fail_refund", uuid4(), claim)
        assert failed.pending_cents == 7000
        assert failed.adjustments[0].status == "failed"
        assert failed.available_cents == 3000
        with pytest.raises(FinanceConflict):
            finance.adjust(order, uuid4(), 4000, "discount")
        retry = finance.retry(order, claim)
        assert retry.adjustments[0].id == claim
        assert retry.adjustments[0].attempt_id != failed.adjustments[0].attempt_id
        assert retry.available_cents == 3000
        assert finance.retry(order, claim) == retry
    with ledger() as finance:
        done = finance.simulate(order, "refund", uuid4(), claim)
        assert done.refunded_cents == 7000
        assert done.pending_cents == 0
        assert done.available_cents == 3000
        assert done.commission_cents == 150
        assert finance.simulate(order, "refund", uuid4(), claim) == done


@pytest.mark.parametrize("blocked", [False, True])
def test_d2_expiry_cannot_enable_capture_without_a_charge_attempt(blocked: bool) -> None:
    order = uuid4()
    payment(order)
    with ledger() as finance:
        if blocked:
            finance.suspend(order, True)
            assert finance.simulate(order, "issue", uuid4()).status == "held"
        expired = finance.simulate(order, "expire", uuid4())
        assert expired.status == "expired"
        assert expired.pending_cents == expired.captured_cents == 0
    with ledger() as finance:
        with pytest.raises(FinanceConflict):
            finance.simulate(order, "capture", uuid4())
        assert finance.read(order) == expired


@pytest.mark.parametrize("dispatch", ["issue", "timeout"])
def test_d2_late_capture_requires_a_sent_or_uncertain_charge(
    dispatch: Literal["issue", "timeout"],
) -> None:
    order = uuid4()
    payment(order)
    with ledger() as finance:
        finance.simulate(order, dispatch, uuid4())
        assert finance.simulate(order, "expire", uuid4()).status == "expired"
    with ledger() as finance:
        late = finance.simulate(order, "capture", uuid4())
        assert late.status == "resolution"
        assert late.pending_cents == late.captured_cents == 10_000
        assert len(late.adjustments) == 1
        assert finance.simulate(order, "capture", uuid4()) == late


@pytest.mark.parametrize("security", [True, False])
def test_d2_existing_suspension_holds_a_charge_and_a_late_capture_opens_a_case(
    security: bool,
) -> None:
    queued, issued = uuid4(), uuid4()
    payment(queued)
    payment(issued)
    with ledger() as finance:
        assert finance.suspend(queued, security).status == "held"
        assert finance.simulate(queued, "issue", uuid4()).status == "held"
        finance.simulate(issued, "issue", uuid4())
        finance.suspend(issued, security)
        expired = finance.simulate(issued, "expire", uuid4())
        assert expired.captured_cents == 0
        assert expired.status == "expired"
        received = finance.simulate(issued, "capture", uuid4())
        assert received.captured_cents == 10_000
        assert received.status == "resolution"
        assert received.pending_cents == 10_000
        assert finance.simulate(issued, "expire", uuid4()) == received


def test_d2_the_worker_reconciles_but_cannot_charge_or_leak_a_suspended_order() -> None:
    order = uuid4()
    payment(order)
    with ledger() as finance:
        finance.simulate(order, "issue", uuid4())
    worker = database("grade_worker", "WORKER_PASSWORD")
    with worker.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:shop,true)"), {"shop": str(aurora)})
        desk = Finance(db, aurora)
        with pytest.raises(FinanceConflict):
            desk.simulate(order, "issue", uuid4())
        assert desk.suspend(order, True).status == "held"
        assert desk.simulate(order, "reconcile", uuid4()).status == "held"
        assert desk.simulate(order, "expire", uuid4()).status == "expired"
        report = desk.simulate(order, "capture", uuid4())
        assert report.pending_cents == report.captured_cents == 10_000
        assert report.adjustments[0].reason == "undeliverable"
        with pytest.raises(FinanceConflict):
            Finance(db, mare).read(order)
    with database("grade_app", "DB_PASSWORD").begin() as app:
        app.execute(text("SELECT set_config('app.store_id',:shop,true)"), {"shop": str(aurora)})
        with pytest.raises(FinanceConflict):
            Finance(app, aurora).read(order)
        assert not app.scalar(text("SELECT has_table_privilege('payment_orders','select')"))
        assert not app.scalar(text("SELECT has_table_privilege('payment_movements','insert')"))


@pytest.mark.parametrize(("reason", "task"), [("security", "expiring"), ("commercial", "held")])
def test_d2_holds_queued_and_issued_orders_in_the_suspension_transaction(
    reason: str, task: str
) -> None:
    queued, issued = uuid4(), uuid4()
    # Roll back the host change, revocation and synthetic obligations together.
    with schema.connect() as db:
        db.execute(text("SELECT set_config('app.store_id',:shop,true)"), {"shop": str(aurora)})
        finance = Finance(db, aurora)
        finance.open(queued, 10_000, owner)
        finance.open(issued, 10_000, owner)
        finance.simulate(issued, "issue", uuid4())
        db.execute(
            text("UPDATE store_hosts SET active=false,suspension_reason=:why WHERE store_id=:shop"),
            {"why": reason, "shop": aurora},
        )
        assert finance.read(queued).status == "held"
        assert finance.read(issued).status == "held"
        jobs = db.execute(
            text("SELECT order_id,state FROM payment_outbox WHERE order_id IN (:a,:b)"),
            {"a": queued, "b": issued},
        )
        assert {row.order_id: row.state for row in jobs} == {queued: "held", issued: task}
        payment_won = finance.simulate(issued, "capture", uuid4())
        assert payment_won.status == "resolution"
        assert finance.simulate(issued, "expire", uuid4()) == payment_won
        assert finance.simulate(queued, "expire", uuid4()).captured_cents == 0


def test_a_dispute_and_a_refund_timeout_must_be_reconciled_before_a_new_claim() -> None:
    order, claim = uuid4(), uuid4()
    captured(order)
    with ledger() as finance:
        assert finance.simulate(order, "dispute", uuid4()).available_cents == 0
        with pytest.raises(FinanceConflict):
            finance.adjust(order, claim, 7000, "discount")
        assert finance.simulate(order, "release_dispute", uuid4()).available_cents == 10_000
        finance.adjust(order, claim, 7000, "discount")
    with ledger() as finance:
        timeout = finance.simulate(order, "refund_timeout", uuid4(), claim)
        assert timeout.pending_cents == 7000
        assert timeout.adjustments[0].status == "uncertain"
        with pytest.raises(FinanceConflict):
            finance.retry(order, claim)
        done = finance.simulate(order, "reconcile", uuid4(), claim)
        assert done.refunded_cents == 7000
        assert done.available_cents == 3000
        assert done.adjustments[0].status == "refunded"
        assert finance.simulate(order, "refund", uuid4(), claim) == done


def test_an_unresolved_refund_in_mare_keeps_its_original_protocol_for_restore() -> None:
    order, claim, timeout = uuid4(), uuid4(), uuid4()
    with ledger(mare) as finance:
        finance.open(order, 10_000, owner)
    with ledger(mare) as finance:
        finance.simulate(order, "issue", uuid4())
        finance.simulate(order, "capture", uuid4())
        finance.adjust(order, claim, 3000, "discount")
    with ledger(mare) as finance:
        snapshot = finance.simulate(order, "refund_timeout", timeout, claim)
        assert snapshot.available_cents == 7000
        assert snapshot.adjustment(claim).status == "uncertain"
        assert finance.simulate(order, "refund_timeout", timeout, claim) == snapshot
    with ledger() as other, pytest.raises(FinanceConflict):
        other.read(order)


def test_worker_reconciles_distinct_movements_in_utc_even_with_redelivery() -> None:
    from marketplace.modules.payments.public import daily_report

    order, claim = uuid4(), uuid4()
    captured(order)
    with ledger() as finance:
        finance.simulate(order, "capture", uuid4())
        finance.adjust(order, claim, 3000, "discount")
    with ledger() as finance:
        finance.simulate(order, "refund", uuid4(), claim)
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:shop,true)"), {"shop": str(aurora)})
        day = db.scalar(
            text("""
                SELECT (max(recorded_at) AT TIME ZONE 'UTC')::date
                FROM payment_movements WHERE order_id=:ord
            """),
            {"ord": order},
        )
        assert day is not None
    with database("grade_worker", "WORKER_PASSWORD").begin() as worker:
        worker.execute(text("SET TRANSACTION READ ONLY"))
        report = daily_report(worker, aurora, day)
        assert report.store == aurora
        assert report.refunded_cents >= 3000
        assert all(case.order != order for case in report.cases)
    with database("grade_app", "DB_PASSWORD").begin() as app:
        assert not app.scalar(
            text("SELECT has_function_privilege('payment_reconciliation(uuid,date)','execute')")
        )
