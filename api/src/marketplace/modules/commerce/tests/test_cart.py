"""The same blue shirt can have two distinct promises to the customer."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from marketplace.modules.commerce.domain.cart import (
    Basket,
    CartConflict,
    ChangeCart,
    Choice,
    InvalidCart,
    options,
)
from marketplace.modules.commerce.domain.purchase import Offer, OfferChanged

at = datetime(2026, 12, 22, 19, tzinfo=UTC)
shirt = Offer(UUID(int=301), "ORLA-27", "Camisa titular", 4, 10_000)
ana = Choice(shirt.id, shirt.revision, "ORLA-27-AZ", "M", 1, "ANA 10")
bia = replace(ana, print="BIA 11")


def add(basket: Basket, choice: Choice, *, distinct: bool = True) -> Basket:
    command = ChangeCart(basket.intent, basket.revision, "add", None, choice, None, None)
    return basket.change(command, shirt, distinct, at)


def test_d6_two_prints_survive_edit_and_removal_independently() -> None:
    first = add(Basket.empty(), ana)
    both = add(first, bia)
    assert both.lines[0] == first.lines[0]
    assert both.lines[1].id != first.lines[0].id
    assert both.total_cents == 20_000
    edit = ChangeCart(
        both.intent,
        both.revision,
        "edit",
        both.lines[1].id,
        replace(bia, print="BIA 12"),
        None,
        None,
    )
    updated = both.change(edit, shirt, True, at)
    assert updated.intent != both.intent
    assert updated.revision == both.revision + 1
    assert updated.lines[1].id == both.lines[1].id
    assert [line.print for line in updated.lines] == ["ANA 10", "BIA 12"]
    remove = ChangeCart(
        updated.intent, updated.revision, "remove", both.lines[1].id, None, None, None
    )
    assert updated.change(remove, None, True, at).lines == first.lines
    with pytest.raises(CartConflict):
        updated.change(edit, shirt, True, at)


def test_d6_restricted_store_checks_the_edited_line_against_its_siblings() -> None:
    basket = add(Basket.empty(), ana, distinct=False)
    with pytest.raises(CartConflict):
        add(basket, bia, distinct=False)
    assert len(basket.lines) == 1
    pair = add(basket, ana, distinct=False)
    edit = ChangeCart(pair.intent, pair.revision, "edit", pair.lines[0].id, bia, None, None)
    with pytest.raises(CartConflict):
        pair.change(edit, shirt, False, at)
    changed = pair.change(replace(edit, selection=replace(bia, size="G")), shirt, False, at)
    assert changed.lines[0].print == "BIA 11"
    assert changed.lines[1].print == "ANA 10"


def test_t1_expiry_replaces_the_intention_and_requires_a_new_confirmation() -> None:
    full = add(Basket.empty(), ana)
    command = ChangeCart(full.intent, full.revision, "terms", None, None, "pickup", "TORCIDA10")
    quote = full.change(command, None, True, at)
    assert quote.valid_until == at + timedelta(minutes=15)
    assert quote.total_cents == 9_000
    assert quote.refresh(at + timedelta(seconds=899)) == quote
    expired = quote.refresh(at + timedelta(minutes=15))
    assert expired.total_cents == 10_000
    assert expired.coupon is None
    assert expired.valid_until is None
    assert expired.intent != quote.intent
    assert expired.lines == quote.lines
    assert expired.refresh(at + timedelta(hours=1)) == expired
    with pytest.raises(CartConflict):
        expired.require(quote.intent, quote.revision)


def test_shipping_is_not_discounted_and_edits_do_not_renew_the_coupon() -> None:
    full = add(Basket.empty(), ana)
    command = ChangeCart(full.intent, full.revision, "terms", None, None, "shipping", "TORCIDA10")
    quote = full.change(command, None, True, at)
    assert quote.total_cents == 10_500
    later = replace(command, intent=quote.intent, revision=quote.revision)
    reapplied = quote.change(later, None, True, at + timedelta(minutes=13))
    assert reapplied.valid_until == quote.valid_until
    remove = ChangeCart(quote.intent, quote.revision, "remove", quote.lines[0].id, None, None, None)
    empty = quote.change(remove, None, True, at)
    assert empty.total_cents == 0
    assert empty.valid_until is None


def test_f4_only_the_selected_available_variant_is_accepted() -> None:
    assert [option.color for option in options(shirt)] == ["blue", "white", "green"]
    green = replace(ana, sku="ORLA-27-VD")
    assert add(Basket.empty(), green).lines[0].color == "green"
    for invalid in (
        replace(ana, sku="ORLA-27-X"),
        replace(ana, revision=3),
        replace(ana, offer_id=uuid4()),
    ):
        with pytest.raises(OfferChanged):
            add(Basket.empty(), invalid)


@pytest.mark.parametrize("bad", ["  ", "A\nB", "\u202eANA", "A" * 21, "---", "<b>X</b>"])
def test_bad_print_never_enters_a_line(bad: str) -> None:
    with pytest.raises(InvalidCart):
        replace(ana, print=bad)


def test_print_comparison_uses_normalized_names() -> None:
    label = replace(ana, print="  e\u0301rica   d'Água  10 ")
    assert label.print == "ÉRICA D'ÁGUA 10"
    assert replace(ana, print=None).print is None


@pytest.mark.parametrize("quantity", [0, -1, 11, True])
def test_quantity_has_bounds_and_is_not_a_boolean(quantity: int) -> None:
    with pytest.raises(InvalidCart):
        replace(ana, quantity=quantity)


def test_cannot_smuggle_terms_into_a_line_command() -> None:
    basket = Basket.empty()
    with pytest.raises(InvalidCart):
        ChangeCart(basket.intent, 1, "add", None, ana, "pickup", "TORCIDA10")
    with pytest.raises(InvalidCart):
        ChangeCart(basket.intent, 1, "terms", None, None, "pickup", "OUTRO")
    with pytest.raises(CartConflict):
        basket.require(uuid4(), basket.revision)
