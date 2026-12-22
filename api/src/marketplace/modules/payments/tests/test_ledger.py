from uuid import UUID, uuid4

import pytest

from ..domain.ledger import (
    Balance,
    FinanceConflict,
    Reconciliation,
    Refund,
    split_cents,
)


def test_rounding_is_stable_across_a_partial_refund_and_the_last_cent() -> None:
    assert split_cents(1000, 3) == (333, 333, 334)
    initial = Balance(100_000, captured=100_000)
    after = Balance(100_000, captured=100_000, refunded=20_000)
    assert initial.commission - after.commission == after.reversed_commission
    assert after.net == 80_000
    assert after.seller == after.net - after.commission
    assert Balance(1, captured=1, refunded=1).commission == 0


def test_b1_excess_receipt_is_a_liability_not_another_sale() -> None:
    balance = Balance(10_000, captured=20_000)
    assert balance.excess == 10_000
    assert balance.available == 10_000
    assert balance.commission == Balance(10_000, captured=10_000).commission
    assert balance.seller + balance.commission == 10_000


def test_d1_failed_refund_keeps_the_debt_until_it_moves_to_the_ledger() -> None:
    before = Balance(10_000, captured=10_000, pending=7000)
    after = Balance(10_000, captured=10_000, refunded=7000)
    assert before.available == after.available == 3000
    assert before.net == 10_000
    assert after.net == 3000
    with pytest.raises(FinanceConflict):
        before.reserve(4000)
    before.reserve(3000)


def test_overlap_of_dispute_and_pending_refund_cannot_release_credit() -> None:
    balance = Balance(10_000, captured=10_000, pending=7000, disputed=5000)
    assert balance.available == 0
    with pytest.raises(FinanceConflict):
        balance.reserve(1)


@pytest.mark.parametrize("amount", [0, -1, True, 10.0, 10001])
def test_refunds_cannot_create_negative_or_fractional_liabilities(amount: int) -> None:
    with pytest.raises(FinanceConflict):
        Balance(10_000, captured=10_000).reserve(amount)


@pytest.mark.parametrize(
    ("reason", "line", "quantity"),
    [
        ("cancel", None, 1),
        ("cancel", uuid4(), 0),
        ("discount", uuid4(), 1),
        ("discount", None, 1),
    ],
)
def test_b2_rebate_does_not_implicitly_cancel_a_unit(
    reason: str, line: UUID | None, quantity: int
) -> None:
    with pytest.raises(FinanceConflict):
        Refund(uuid4(), 1000, reason, line, quantity)


def test_settlement_checks_one_cent_and_missing_payout_per_order() -> None:
    exact = Reconciliation(Balance(1000, captured=1000), captured=1000, refunded=0)
    assert exact.reconcile(exact.book.seller) == ()
    assert exact.reconcile(None) == ("missing_payout",)
    assert exact.reconcile(exact.book.seller - 1) == ("payout_mismatch",)
    missing = Reconciliation(exact.book, captured=999, refunded=0)
    assert missing.reconcile(exact.book.seller) == ("capture_mismatch",)
