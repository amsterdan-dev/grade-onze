from dataclasses import replace
from datetime import date, timedelta
from uuid import uuid4

import pytest

from ..domain.ledger import FinanceConflict
from ..domain.settlement import Entry, reconcile

today = date(2026, 12, 22)
yesterday = today - timedelta(days=1)
shop, order = uuid4(), uuid4()
paid = Entry(shop, order, uuid4(), today, "capture", 10_000)


def test_groups_each_sale_once_and_rejects_an_unmatched_transfer() -> None:
    dashboard = reconcile(shop, today, [paid], [paid, paid], {order: 9500})
    assert dashboard.orders == 1
    assert dashboard.captured_cents == 10_000
    assert dashboard.commission_cents == 500
    assert dashboard.seller_cents == 9500
    assert not dashboard.cases
    missing = reconcile(shop, today, [paid], [paid], {})
    assert [case.reason for case in missing.cases] == ["missing_payout"]


def test_offsetting_cent_differences_cannot_hide_an_error_in_two_movements() -> None:
    reverse = Entry(shop, order, uuid4(), today, "refund", 3000)
    report = reconcile(
        shop,
        today,
        [paid, reverse],
        [replace(paid, cents=9999), replace(reverse, cents=2999)],
        {order: 6650},
    )
    assert {case.reason for case in report.cases} >= {"capture_mismatch", "refund_mismatch"}
    assert all(case.owner == "financeiro" for case in report.cases)


def test_only_the_current_days_refund_changes_the_cumulative_commission() -> None:
    original = replace(paid, day=yesterday)
    reverse = Entry(shop, order, uuid4(), today, "refund", 3333)
    report = reconcile(shop, today, [original, reverse], [original, reverse], {order: -3166})
    assert report.captured_cents == 0
    assert report.refunded_cents == 3333
    assert report.commission_cents == -167
    assert report.seller_cents == -3166
    assert not report.cases


def test_an_unknown_movement_is_distinct_from_a_missing_payout_and_never_adds_sales() -> None:
    stranger = replace(paid, order=uuid4(), id=uuid4())
    report = reconcile(shop, today, [], [stranger], {})
    assert report.captured_cents == 0
    assert [case.reason for case in report.cases] == ["missing_order"]
    with pytest.raises(FinanceConflict):
        reconcile(uuid4(), today, [], [stranger], {})
