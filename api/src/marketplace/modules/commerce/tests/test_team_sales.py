"""The campaign counts paid pieces. A bank notice never changes a line."""

from collections import Counter
from dataclasses import replace
from uuid import uuid4

import pytest

from marketplace.modules.commerce.domain.team_sales import TeamConflict, TeamLine, TeamSale


def shirts() -> TeamSale:
    return TeamSale(
        uuid4(),
        uuid4(),
        2,
        (TeamLine(uuid4(), "blue", 10_000, False), TeamLine(uuid4(), "white", 10_000, False)),
        paid=True,
        blocked=False,
    )


@pytest.mark.parametrize(
    ("group", "blue", "white", "minimum"),
    [("blue", 14, 10, True), ("white", 15, 9, False), (None, 15, 10, True)],
)
def test_b2_only_removing_the_white_shirt_defeats_the_minimum(
    group: str | None, blue: int, white: int, minimum: bool
) -> None:
    sale = shirts()
    line_id = next((line.id for line in sale.lines if line.group == group), None)
    changed = sale.adjust(10_000, line_id)
    remaining = Counter(blue=14, white=9)
    remaining.update(line.group for line in changed.active)
    assert remaining == {"blue": blue, "white": white}
    assert (min(remaining.values()) >= 10) is minimum
    assert changed.blocked
    # The confirmed refund settles a claim. It never removes a second shirt.
    settled = replace(changed, blocked=False)
    assert settled.active == changed.active


def test_d1_a_second_cancellation_of_the_same_unit_is_forbidden() -> None:
    sale = shirts()
    blue, white = sale.lines
    lost_white = sale.adjust(10_000, white.id)
    assert lost_white.active == (blue,)
    with pytest.raises(TeamConflict):
        lost_white.adjust(10_000, white.id)
    assert not lost_white.adjust(10_000, blue.id).active


def test_d1_a_cancelled_piece_must_belong_to_this_sale_and_match_the_price() -> None:
    sale = shirts()
    with pytest.raises(TeamConflict):
        sale.adjust(9_999, sale.lines[0].id)
    with pytest.raises(TeamConflict):
        sale.adjust(10_000, uuid4())
    with pytest.raises(TeamConflict):
        replace(sale, paid=False).adjust(10_000, None)


def test_late_or_unpaid_shirts_never_count_towards_the_minimum() -> None:
    assert not replace(shirts(), paid=False, blocked=True).active


def test_joint_closure_reserves_only_the_balance_after_previous_adjustments() -> None:
    sale = shirts()
    blue, white = sale.lines
    after_white = sale.adjust(10_000, white.id)
    due = after_white.compensation(7_000)
    assert [(claim.line_id, claim.cents) for claim in due] == [(blue.id, 7_000)]
    assert after_white.compensation(7_000) == due
    assert not after_white.compensation(0)


def test_joint_closure_uses_distinct_stable_claims_for_distinct_lines() -> None:
    sale = shirts()
    due = sale.compensation(17_000)
    assert [claim.cents for claim in due] == [10_000, 7_000]
    assert len({claim.id for claim in due}) == 2
    assert sale.compensation(17_000) == due
    assert not replace(sale, paid=False).compensation(0)
    with pytest.raises(TeamConflict):
        replace(sale, order_id=None).compensation(17_000)
    with pytest.raises(TeamConflict):
        sale.compensation(20_001)
