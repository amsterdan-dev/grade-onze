from itertools import permutations
from uuid import uuid4

import pytest

from marketplace.modules.commerce.domain.order import (
    LineValue,
    OrderConflict,
    RefundRequest,
    allocate,
    cancellation,
)


@pytest.mark.parametrize(
    ("choice", "blue", "white"), [("blue", 0, 1), ("white", 1, 0), ("discount", 1, 1)]
)
def test_b2_same_money_different_commercial_effect(choice: str, blue: int, white: int) -> None:
    colors = {"blue": uuid4(), "white": uuid4()}
    lines = allocate(tuple(LineValue(line, 1, 10000) for line in colors.values()), 0)
    line_id = colors.get(choice)
    adjustment = (
        RefundRequest("cancel", line_id, 1, 10000)
        if line_id
        else RefundRequest("discount", None, 0, 10000)
    )
    assert [cancellation(line, adjustment, 20_000) for line in lines] == [1 - blue, 1 - white]


def test_d1_recheck_current_quantity_in_all_six_interleavings() -> None:
    line = allocate((LineValue(uuid4(), 1, 10000),), 0)[0]
    request = RefundRequest("cancel", line.id, 1, 10000)
    schedules = [
        p
        for p in permutations("aAbB")
        if p.index("a") < p.index("A") and p.index("b") < p.index("B")
    ]
    assert len(schedules) == 6
    stale = 0
    for schedule in schedules:
        observed = {}
        current = line
        for step in schedule:
            if step.islower():
                observed[step] = current
                continue
            if current.cancelled:
                with pytest.raises(OrderConflict):
                    cancellation(current, request, 0)
                if observed[step.lower()].cancelled == 0:
                    stale += 1
            else:
                current = current.cancel(cancellation(current, request, 10_000))
        assert current.cancelled == 1
    assert stale == 4


def test_rounding_a_coupon_never_loses_the_last_cent_on_partial_cancellation() -> None:
    first, second = allocate((LineValue(uuid4(), 3, 101), LineValue(uuid4(), 1, 101)), 40)
    assert first.net_cents + second.net_cents == 364
    assert first.net_cents == 273
    assert first.return_value(1) == 91
    assert first.cancel(1).return_value(2) == 182
    tiny = allocate((LineValue(uuid4(), 3, 101),), 31)[0]
    assert tiny.return_value(1) + tiny.cancel(1).return_value(2) == 272
    with pytest.raises(OrderConflict):
        cancellation(first, RefundRequest("cancel", first.id, 1, 101), 364)
    with pytest.raises(OrderConflict):
        first.cancel(2).return_value(2)


def test_cancellation_uses_the_exact_credit_left_after_a_discount() -> None:
    line = allocate((LineValue(uuid4(), 1, 10_000),), 0)[0]
    assert line.cancellation_value(1, 7_000) == 7_000
    for amount in (0, 6_999, 7_001, 10_000):
        with pytest.raises(OrderConflict):
            cancellation(line, RefundRequest("cancel", line.id, 1, amount), 7_000)
    assert cancellation(line, RefundRequest("cancel", line.id, 1, 7_000), 7_000) == 1
    assert cancellation(line, RefundRequest("cancel", line.id, 1, 0), 0) == 1
    with pytest.raises(OrderConflict):
        RefundRequest("discount", None, 0, 0)
    with pytest.raises(OrderConflict):
        RefundRequest("cancel", line.id, 1, -1)


def test_a_coupon_can_cover_one_unit_without_losing_the_other_four_cents() -> None:
    separate = allocate(tuple(LineValue(uuid4(), 1, 1) for _ in range(5)), 1)
    first = separate[0]
    assert [line.cancellation_value(1, 4) for line in separate] == [0, 1, 1, 1, 1]
    assert cancellation(first, RefundRequest("cancel", first.id, 1, 0), 4) == 1
    grouped = allocate((LineValue(uuid4(), 5, 1),), 1)[0]
    assert grouped.cancellation_value(1, 4) == 0
    assert grouped.cancel(1).cancellation_value(4, 4) == 4
