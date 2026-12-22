from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest

from marketplace.modules.commerce.application.purchases import (
    BuyerDenied,
    Checkout,
    Identity,
    Journal,
    Purchases,
    ReusedOperation,
)
from marketplace.modules.commerce.domain.purchase import (
    InvalidSelection,
    Offer,
    OfferChanged,
    Receipt,
    Selection,
    accept,
)

host = "aurora.localhost"
identity = Identity("opaque", "protected")
buyer = uuid4()
item = Offer(UUID(int=301), "ORLA-27", "Camisa titular Orla 2027", 1, 14990)
selection = Selection(item.id, item.sku, 1, "M", 3)
operation = uuid4()
placed_at = datetime(2026, 12, 22, tzinfo=UTC)


def record() -> Receipt:
    return accept(item, selection, operation, uuid4(), placed_at)


def test_record_is_an_immutable_price_snapshot_in_centavos() -> None:
    receipt = record()
    assert receipt.operation == operation
    assert receipt.selection == selection
    assert receipt.unit_cents == 14990
    assert receipt.total_cents == 44970
    assert receipt.placed_at == placed_at


@pytest.mark.parametrize("quantity", [0, 11, True, 1.5])
def test_only_whole_units_within_the_lab_limit(quantity: int) -> None:
    with pytest.raises(InvalidSelection):
        accept(item, replace(selection, quantity=quantity), operation, uuid4(), placed_at)


def test_unknown_size_cannot_open_an_order() -> None:
    with pytest.raises(InvalidSelection):
        accept(item, replace(selection, size="PP"), operation, uuid4(), placed_at)


@pytest.mark.parametrize(
    "offer",
    [None, replace(item, id=uuid4()), replace(item, sku="OTHER"), replace(item, revision=2)],
)
def test_review_must_still_describe_the_available_offer(offer: Offer | None) -> None:
    with pytest.raises(OfferChanged):
        accept(offer, selection, operation, uuid4(), placed_at)


def scenario() -> tuple[Purchases, Mock]:
    db = Mock(spec=Journal)
    db.authorize.return_value = True
    db.offer.return_value = item
    db.find.return_value = None
    db.save.side_effect = lambda actor, receipt: receipt
    return Purchases(lambda host, identity: nullcontext(Checkout(db, buyer))), db


def test_a_retry_after_price_change_returns_the_original_receipt() -> None:
    service, db = scenario()
    before = record()
    db.find.return_value = before
    db.offer.return_value = replace(item, unit_cents=16000, revision=2)
    assert service.place(host, identity, operation, selection) == before
    db.offer.assert_not_called()
    db.save.assert_not_called()


@pytest.mark.parametrize("concurrent", [True, False])
def test_never_confirm_a_different_request_for_the_same_key(concurrent: bool) -> None:
    service, db = scenario()
    before = record()
    db.find.return_value = None if concurrent else before
    db.save.side_effect = None
    db.save.return_value = before
    with pytest.raises(ReusedOperation):
        service.place(host, identity, operation, replace(selection, size="G"))


def test_access_is_rechecked_before_reading_even_a_known_operation() -> None:
    service, db = scenario()
    db.authorize.return_value = False
    with pytest.raises(BuyerDenied):
        service.place(host, identity, operation, selection)
    with pytest.raises(BuyerDenied):
        service.history(host, identity)
    db.find.assert_not_called()
    db.history.assert_not_called()
    db.save.assert_not_called()


def test_no_success_can_escape_a_failed_commit() -> None:
    _, db = scenario()

    @contextmanager
    def fail(host: str, identity: Identity | None) -> Iterator[Checkout]:
        yield Checkout(db, buyer)
        raise RuntimeError("commit refused")

    with pytest.raises(RuntimeError, match="commit refused"):
        Purchases(fail).place(host, identity, operation, selection)
    db.save.assert_called_once()


def test_racing_confirmation_wins_over_unpublishing_after_the_first_lookup() -> None:
    service, db = scenario()
    winner = record()
    db.find.side_effect = [None, winner]
    db.offer.return_value = None
    assert service.place(host, identity, operation, selection) == winner
    db.save.assert_not_called()


def test_a_valid_size_may_not_be_made_for_this_shirt() -> None:
    offer = replace(item, sizes=("P", "G"))
    with pytest.raises(InvalidSelection):
        accept(offer, selection, operation, uuid4(), placed_at)
    assert (
        accept(offer, replace(selection, size="G"), operation, uuid4(), placed_at).selection.size
        == "G"
    )
