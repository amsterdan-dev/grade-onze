from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from ..domain.ledger import FinanceConflict
from ..domain.payouts import SettlementKind, SettlementMovement
from ..domain.reports import Period, sales_line, summarize

jan = Period(date(2027, 1, 1), date(2027, 1, 31), 1000)


def move(stamp: str, kind: SettlementKind, value: int) -> SettlementMovement:
    return SettlementMovement(uuid4(), datetime.fromisoformat(stamp), kind, value)


def test_window_books_the_net_reversal_after_midnight_without_a_second_sale() -> None:
    line = sales_line(
        jan,
        uuid4(),
        "direct",
        (
            move("2026-12-31T23:59Z", "capture", 10_000),
            move("2027-01-01T00:00Z", "refund", 3333),
            move("2027-01-31T23:59Z", "reverse", 3166),
            move("2027-01-31T22:00-03:00", "refund", 6667),
        ),
    )
    assert line.sales == line.captured_cents == 0
    assert line.refunded_cents == 3333
    assert line.commission_cents == -167
    assert line.seller_cents == line.transferred_cents == -3166
    total = summarize(jan, (line,), (280, 15))
    assert total.base_cost_cents == 0
    assert total.extra_cost_cents == 295
    assert total.margin_cents == -3461


def test_two_orders_round_separately_and_excess_never_counts_as_a_sale() -> None:
    event = datetime(2027, 1, 1, tzinfo=UTC)
    lines = tuple(
        sales_line(
            jan,
            uuid4(),
            source,
            (
                SettlementMovement(uuid4(), event, "capture", 14990),
                SettlementMovement(uuid4(), event, "excess", 14990),
                SettlementMovement(uuid4(), event, "excess_return", 14990),
            ),
        )
        for source in ("team", "direct")
    )
    total = summarize(jan, lines, (300,))
    assert total.sales == 2
    assert total.commission_cents == 1500
    assert total.seller_cents == 28480
    assert total.base_cost_cents == 2000
    assert total.margin_cents == 26180


def test_rejects_an_inverted_or_unbounded_window_and_an_unsafe_cost() -> None:
    for start, end, cost in (
        (jan.end, jan.start, 0),
        (jan.start, date(2027, 2, 1), 1),
        (jan.start, jan.end, -1),
        (jan.start, jan.end, 100_000_001),
        (jan.start, jan.end, True),
    ):
        with pytest.raises(FinanceConflict):
            Period(start, end, cost)
