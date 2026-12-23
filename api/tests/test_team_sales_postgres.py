"""Real application grants and separate transactions for the uniform drive."""

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from secrets import token_hex
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from marketplace.bootstrap.database import database
from marketplace.integrations.team_sales import TeamConflict, TeamReceipt, TeamSales
from marketplace.modules.payments.public import Finance

pytestmark = pytest.mark.integration
schema = database("grade_schema", "MIGRATION_PASSWORD")
runtime = database("grade_app", "DB_PASSWORD")
worker = database("grade_worker", "WORKER_PASSWORD")
shop = UUID(int=1)
other = UUID(int=2)
buyer = UUID(int=401)
captain = UUID(int=402)
editor = UUID(int=101)
prices = {"blue": 10_000, "white": 10_000}


def scope(db: Connection, store: UUID) -> None:
    db.execute(text("SELECT set_config('app.store_id',:shop,true)"), {"shop": str(store)})


@dataclass(frozen=True, slots=True)
class Drive:
    id: UUID
    member: UUID
    sessions: dict[UUID, str]

    @contextmanager
    def as_actor(self, actor: UUID, store: UUID = shop) -> Iterator[TeamSales]:
        with runtime.begin() as db:
            scope(db, store)
            db.execute(
                text("SELECT set_config('app.purchase_session',:proof,true)"),
                {"proof": self.sessions[actor]},
            )
            yield TeamSales(db, store, self.id, actor)

    def open(self) -> TeamReceipt:
        with self.as_actor(buyer) as sales:
            return sales.open(self.member, 1, prices)

    def issue(self) -> None:
        self.open()
        with self.as_actor(buyer) as sales:
            sales.event(self.member, uuid4(), "issue")

    def paid(self) -> TeamReceipt:
        self.issue()
        with self.as_actor(buyer) as sales:
            return sales.event(self.member, uuid4(), "capture")

    def close(self, phase: str = "refunding") -> None:
        with schema.begin() as db:
            scope(db, shop)
            db.execute(
                text("""
                    UPDATE campaigns SET phase=:phase,
                        closes_at=clock_timestamp()-interval '1 millisecond'
                    WHERE store_id=:shop AND id=:campaign
                """),
                {"phase": phase, "shop": shop, "campaign": self.id},
            )


@pytest.fixture
def drive() -> Iterator[Drive]:
    sessions = {actor: token_hex(32) for actor in (buyer, captain, editor)}
    deal = Drive(uuid4(), uuid4(), sessions)
    rules = {
        "name": "Copa do bairro",
        "model": "Orla",
        "profile": "shirts",
        "prices": prices,
        "minimum": 10,
        "art": {"blue": "Dia", "white": "Noite"},
        "exclusive": True,
        "policy": "joint_refund",
    }
    selection = {
        "name": "Ana",
        "role": "player",
        "number": 10,
        "sizes": {"blue": "M", "white": "G"},
    }
    with schema.begin() as db:
        scope(db, shop)
        for actor, proof in sessions.items():
            db.execute(
                text("INSERT INTO sessions(store_id,actor,token,csrf) VALUES(:s,:a,:p,:c)"),
                {"s": shop, "a": actor, "p": proof, "c": token_hex(32)},
            )
        params = {
            "shop": shop,
            "leader": captain,
            "campaign": deal.id,
            "member": deal.member,
            "actor": buyer,
            "rules": json.dumps(rules),
            "choices": json.dumps(selection),
        }
        db.execute(
            text("""
                INSERT INTO campaigns(store_id,id,captain,phase,exclusive_numbers,closes_at,rules)
                VALUES(:shop,:campaign,:leader,'open',true,now()+interval '1 day',
                    CAST(:rules AS jsonb))
            """),
            params,
        )
        db.execute(
            text("""
                INSERT INTO campaign_members(store_id,campaign_id,id,actor,choices,revision)
                VALUES(:shop,:campaign,:member,:actor,CAST(:choices AS jsonb),1)
            """),
            params,
        )
        db.execute(
            text("""
                INSERT INTO roster_assignments(
                    store_id,campaign_id,member_id,number,exclusive_numbers)
                VALUES(:shop,:campaign,:member,10,true)
            """),
            params,
        )
    try:
        yield deal
    finally:
        # Preserve only business history, including cancellation references for restore.
        with schema.begin() as db:
            scope(db, shop)
            for proof in sessions.values():
                db.execute(text("DELETE FROM sessions WHERE token=:proof"), {"proof": proof})


def test_worker_capture_advances_the_grid_once_even_with_a_browser_replay(drive: Drive) -> None:
    drive.issue()
    with drive.as_actor(buyer) as sales:
        order = sales.read(drive.member).payment.order_id
    notice = uuid4()
    for key in (notice, notice, uuid4()):
        with worker.begin() as db:
            scope(db, shop)
            receipt = Finance(db, shop).simulate(order, "capture", key)
            assert receipt.captured_cents == 20_000
    with drive.as_actor(buyer) as sales:
        result = sales.event(drive.member, uuid4(), "capture")
        assert len(result.sale.active) == 2
    with schema.begin() as db:
        scope(db, shop)
        revision = db.scalar(
            text("SELECT grid_revision FROM campaigns WHERE store_id=:shop AND id=:id"),
            {"shop": shop, "id": drive.id},
        )
        assert revision == 1


def test_worker_capture_can_retry_without_waiting_on_the_roster_lock(drive: Drive) -> None:
    drive.issue()
    with drive.as_actor(buyer) as sales:
        order = sales.read(drive.member).payment.order_id
    key = uuid4()
    with schema.begin() as owner:
        scope(owner, shop)
        owner.execute(
            text("SELECT FROM campaigns WHERE store_id=:shop AND id=:id FOR SHARE"),
            {"shop": shop, "id": drive.id},
        )
        with worker.connect() as db:
            scope(db, shop)
            db.execute(text("SET LOCAL statement_timeout='3s'"))
            with pytest.raises(DBAPIError) as error:
                Finance(db, shop).simulate(order, "capture", key)
            assert getattr(error.value.orig, "sqlstate", None) == "55P03"
    with worker.begin() as db:
        scope(db, shop)
        finance = Finance(db, shop)
        assert finance.read(order).captured_cents == 0
        assert finance.simulate(order, "capture", key).captured_cents == 20_000


@pytest.mark.parametrize(
    ("index", "remaining"), [(0, ["white"]), (1, ["blue"]), (None, ["blue", "white"])]
)
def test_b2_a_refund_notice_does_not_cancel_another_piece(
    drive: Drive, index: int | None, remaining: list[str]
) -> None:
    initial = drive.paid()
    with drive.as_actor(buyer) as sales:
        assert sales.event(drive.member, uuid4(), "capture") == initial
    key = uuid4()
    line = initial.sale.lines[index].id if index is not None else None
    with drive.as_actor(editor) as sales:
        changed = sales.adjust(drive.member, key, 10_000, line)
        assert changed.sale.blocked
        assert changed == sales.adjust(drive.member, key, 10_000, line)
        assert [unit.group for unit in changed.sale.active] == remaining
    with drive.as_actor(editor) as sales:
        final = sales.event(drive.member, uuid4(), "refund", key)
        assert final == sales.event(drive.member, uuid4(), "refund", key)
        assert final.sale.active == changed.sale.active
        assert not final.sale.blocked
        assert final.payment.net_cents == 10_000
        assert len(final.payment.adjustments) == 1
        assert final.payment.adjustment(key).line_id == line


def test_d1_two_requests_for_the_same_white_shirt_only_reserve_one_refund(drive: Drive) -> None:
    white = drive.paid().sale.lines[1]
    barrier = Barrier(2, timeout=10)

    def compete() -> bool:
        try:
            with drive.as_actor(editor) as sales:
                assert white in sales.read(drive.member).sale.active
                barrier.wait()
                sales.adjust(drive.member, uuid4(), 10_000, white.id)
                return True
        except TeamConflict:
            return False

    with ThreadPoolExecutor(2) as pool:
        actions = [pool.submit(compete) for _ in range(2)]
        assert sorted(action.result() for action in actions) == [False, True]
    with drive.as_actor(buyer) as sales:
        receipt = sales.read(drive.member)
        assert receipt.payment.pending_cents == 10_000
        assert [line.group for line in receipt.sale.active] == ["blue"]
        assert len(receipt.payment.adjustments) == 1


def test_joint_refund_preserves_prior_claims_and_only_compensates_the_remainder(
    drive: Drive,
) -> None:
    blue, white = drive.paid().sale.lines
    rebate, cancelled = uuid4(), uuid4()
    with drive.as_actor(editor) as sales:
        sales.adjust(drive.member, rebate, 3_000)
        sales.adjust(drive.member, cancelled, 10_000, white.id)
        sales.event(drive.member, uuid4(), "fail_refund", cancelled)
    drive.close()
    with drive.as_actor(editor) as sales:
        (closed,) = sales.compensate()
        assert closed.blocked
        assert not closed.active
        book = sales.read(drive.member).payment
        assert len(book.adjustments) == 3
        assert book.pending_cents == 20_000
        assert book.available_cents == 0
        final = next(item for item in book.adjustments if item.line_id == blue.id)
        assert final.amount_cents == 7_000
    with drive.as_actor(editor) as sales:
        assert sales.compensate() == (closed,)
        assert sales.read(drive.member).payment == book
        sales.event(drive.member, uuid4(), "retry", cancelled)
        for claim in (cancelled, rebate, final.id):
            sales.event(drive.member, uuid4(), "refund", claim)
        resolved = sales.read(drive.member)
        assert not resolved.sale.blocked
        assert resolved.payment.net_cents == 0
        assert not resolved.sale.active
        assert sales.compensate() == (resolved.sale,)


def test_joint_refund_waits_for_the_dispute_and_never_refunds_zero_cents(drive: Drive) -> None:
    drive.paid()
    rebate = uuid4()
    with drive.as_actor(editor) as sales:
        sales.adjust(drive.member, rebate, 15_000)
        sales.event(drive.member, uuid4(), "refund", rebate)
        sales.event(drive.member, uuid4(), "dispute")
    drive.close()
    with drive.as_actor(editor) as sales:
        (held,) = sales.compensate()
        assert held.blocked
        assert len(held.active) == 2
        assert len(sales.read(drive.member).payment.adjustments) == 1
        sales.event(drive.member, uuid4(), "release_dispute")
        (closing,) = sales.compensate()
        assert not closing.active
        claims = sales.read(drive.member).payment.adjustments
        assert sorted(item.amount_cents for item in claims) == [5_000, 15_000]
        assert sales.compensate() == (closing,)


def test_the_keeper_kit_is_one_obligation_even_with_three_sizes(drive: Drive) -> None:
    with schema.begin() as db:
        scope(db, shop)
        db.execute(
            text("""
                UPDATE campaigns SET rules=rules || CAST(:kit AS jsonb)
                WHERE store_id=:shop AND id=:campaign
            """),
            {
                "shop": shop,
                "campaign": drive.id,
                "kit": json.dumps(
                    {"profile": "kit", "prices": {"kit": 20_000}, "art": {"kit": "Jogo"}}
                ),
            },
        )
        db.execute(
            text("""
                UPDATE campaign_members SET choices=choices || CAST(:selection AS jsonb)
                WHERE store_id=:shop AND campaign_id=:campaign AND id=:member
            """),
            {
                "shop": shop,
                "campaign": drive.id,
                "member": drive.member,
                "selection": json.dumps(
                    {"role": "keeper", "sizes": {"kit": "G", "shorts": "M", "socks": "GG"}}
                ),
            },
        )
    with drive.as_actor(buyer) as sales:
        sales.open(drive.member, 1, {"kit": 20_000})
    with drive.as_actor(buyer) as sales:
        sales.event(drive.member, uuid4(), "issue")
        receipt = sales.event(drive.member, uuid4(), "capture")
        assert [line.group for line in receipt.sale.active] == ["kit"]
        assert receipt.payment.captured_cents == 20_000


@pytest.mark.parametrize("expire_first", [True, False])
def test_deadline_excludes_even_a_capture_before_the_expiry_notification(
    drive: Drive, expire_first: bool
) -> None:
    drive.issue()
    drive.close("open")
    if expire_first:
        with drive.as_actor(editor) as sales:
            sales.expire_due()
            assert sales.read(drive.member).payment.status == "expired"
    with drive.as_actor(buyer) as sales:
        late = sales.event(drive.member, uuid4(), "capture")
        assert late.payment.status == "resolution"
        assert late.payment.pending_cents == 20_000
        assert not late.sale.active
        assert late.sale.blocked
        assert late == sales.event(drive.member, uuid4(), "capture")


def test_sale_belongs_to_the_payer_and_keeps_the_accepted_prices(drive: Drive) -> None:
    with pytest.raises(TeamConflict), drive.as_actor(buyer) as sales:
        sales.open(drive.member, 1, {"blue": 100, "white": 10_000})
    with pytest.raises(TeamConflict), drive.as_actor(buyer) as sales:
        sales.open(drive.member, 2, prices)
    with pytest.raises(TeamConflict), drive.as_actor(captain) as sales:
        sales.open(drive.member, 1, prices)
    opened = drive.open()
    assert opened == drive.open()
    with drive.as_actor(buyer) as sales:
        assert sales.receipts(sales.facts()) == (opened,)
    with drive.as_actor(editor) as sales:
        (known,) = sales.receipts(sales.facts())
        assert known.payment == opened.payment
    with drive.as_actor(captain) as sales:
        (summary,) = sales.facts()
        assert summary.order_id is None
        assert all(line.unit_cents is None for line in summary.lines)
        assert not {line.id for line in summary.lines} & {line.id for line in opened.sale.lines}
        assert (summary,) == sales.facts()
        assert sales.receipts((summary,)) == ()
        with pytest.raises(TeamConflict):
            sales.receipts((opened.sale,))
    with pytest.raises(TeamConflict), drive.as_actor(captain) as sales:
        sales.read(drive.member)
    with pytest.raises(TeamConflict), drive.as_actor(buyer, other) as sales:
        sales.read(drive.member)
    with pytest.raises(TeamConflict), drive.as_actor(editor) as sales:
        sales.event(drive.member, uuid4(), "issue")
    with pytest.raises(TeamConflict), drive.as_actor(editor) as sales:
        sales.expire_due()
    with runtime.begin() as db:
        for table in ("team_orders", "team_lines", "team_cancellations"):
            assert not db.scalar(
                text("SELECT has_table_privilege(:name,'SELECT,INSERT,UPDATE,DELETE')"),
                {"name": table},
            )
