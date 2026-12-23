"""Seller funds cannot become a real or duplicate transfer in the rehearsal."""

from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from marketplace.modules.payments.application.settlements import Position
from marketplace.modules.payments.domain.ledger import Balance
from marketplace.modules.payments.domain.payouts import (
    Allocation,
    SettlementKind,
    SettlementMovement,
    daily,
)


def test_release_only_after_delivery_and_never_twice() -> None:
    full = Balance(10_000, 10_000)
    waiting = Allocation(full, 0, delivered=False)
    assert waiting.held == 9_500
    assert waiting.confirm == waiting.reverse == 0
    ready = Allocation(full, 0, delivered=True)
    assert ready.confirm == 9_500
    assert not ready.held
    posted = Allocation(full, 9_500, delivered=True)
    assert posted.confirm == posted.reverse == 0


def test_only_confirmed_refunds_change_the_seller_and_platform_balances() -> None:
    held = Balance(10_000, 10_000, pending=3_000)
    assert Allocation(held, 0, True).held == 9_500
    assert not Allocation(held, 9_500, True).reverse
    paid = Balance(10_000, 10_000, refunded=3_000)
    assert Allocation(paid, 0, True).confirm == 6_650
    assert Allocation(paid, 9_500, True).reverse == 2_850
    assert Allocation(paid, 6_650, True).reverse == 0
    assert paid.reversed_commission == 150


def test_dispute_holds_unpaid_funds_and_reverses_paid_funds_once() -> None:
    disputed = Balance(10_000, 10_000, disputed=10_000)
    assert Allocation(disputed, 0, True).held == 9_500
    assert Allocation(disputed, 9_500, True).reverse == 9_500
    assert not Allocation(disputed, 0, True).confirm
    assert not Allocation(disputed, 0, True).reverse
    # An overlapping outstanding claim must be reconciled before moving the funds.
    overlap = Balance(10_000, 10_000, pending=7_000, disputed=10_000)
    assert Allocation(overlap, 9_500, True).reverse == 0


def test_a_one_cent_difference_must_be_resolved_on_the_order_that_caused_it() -> None:
    balance = Balance(10_000, 10_000)
    short = Allocation(balance, 9_499, True)
    extra = Allocation(balance, 9_501, True)
    assert short.confirm == extra.reverse == 1
    assert extra.confirm == short.reverse == 0


@pytest.mark.parametrize(
    ("freight", "prior", "pending", "still_due"),
    [
        (None, 0, 0, None),
        (0, 0, 0, 0),
        (1500, 0, 0, 1500),
        (1500, 400, 0, 1100),
        (1500, 400, 1100, 0),
        (1500, 1500, 0, 0),
    ],
)
def test_fully_cancelled_freight_is_a_refund_decision_and_never_another_delivery(
    freight: int | None, prior: int, pending: int, still_due: int | None
) -> None:
    total = 10_000 + (1500 if freight is None else freight)
    goods = 5000 if freight is None else 10_000
    book = Balance(total, total, refunded=goods + prior, pending=pending)
    item = Position(
        uuid4(),
        "direct",
        "revision",
        book,
        0,
        False,
        False,
        False,
        False,
        (),
        cancelled_shipping=freight,
    ).project()
    assert item.shipping_refund_cents == still_due
    assert ("delivery" in item.issues) == (freight is None)
    assert ("shipping_refund" in item.issues) == bool(still_due)
    assert item.pending_cents == pending
    assert item.confirm_cents == 0
    assert item.held_cents == book.seller
    assert not item.delivered


@pytest.mark.parametrize("cause", ["excess", "suspended", "difference"])
def test_never_release_a_doubtful_amount(cause: str) -> None:
    balance = Balance(10_000, 20_000 if cause == "excess" else 10_000)
    item = Allocation(balance, 0, True, cause == "suspended", cause == "difference")
    assert item.held == 9_500
    assert item.confirm == item.reverse == 0


def test_daily_delta_uses_utc_and_reverses_the_cumulative_fee_to_the_cent() -> None:
    def entry(d: int, kind: SettlementKind, value: int) -> SettlementMovement:
        return SettlementMovement(uuid4(), datetime(2027, 1, d, 0, 5, tzinfo=UTC), kind, value)

    entries = (
        entry(1, "capture", 10_000),
        entry(1, "confirm", 9_500),
        entry(2, "refund", 3_333),
        entry(2, "reverse", 3_166),
        entry(3, "refund", 6_667),
        entry(3, "reverse", 6_334),
    )
    first = daily(entries, date(2027, 1, 1))
    second = daily(entries, date(2027, 1, 2))
    last = daily(entries, date(2027, 1, 3))
    assert first.seller_cents == first.transferred_cents == 9_500
    assert second.commission_cents == -167
    assert second.seller_cents == second.transferred_cents == -3_166
    assert first.commission_cents + second.commission_cents + last.commission_cents == 0
    assert sum(x.transferred_cents for x in (first, second, last)) == 0
