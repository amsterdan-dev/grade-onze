from contextlib import nullcontext
from dataclasses import replace
from unittest.mock import Mock
from uuid import UUID

import pytest

from marketplace.modules.platform.application.listings import ListingDesk, Listings
from marketplace.modules.platform.application.stores import AccessDenied
from marketplace.modules.platform.application.team_keys import Authenticator, Context, Key, Owner
from marketplace.modules.platform.domain.listings import (
    Decision,
    InvalidDecision,
    Listing,
    ListingPage,
    ListingQuery,
)
from marketplace.modules.platform.domain.moderation import Target

context = Context("central.localhost", "https://central.localhost", "local", "proof")
key = Key(b"identifier", b"public", 0)
operator = Owner(UUID(int=201), "operadora@example.test", 1, key)
shop = Target(UUID(int=1), "aurora.localhost", "Aurora", 2)
item = Listing(
    shop, UUID(int=301), "ORLA-27", 3, "Camisa Orla", 15990, ("P", "G"), False, None, None
)
held = replace(item, held=True, reason="identity", receipt=UUID(int=17))
request = ListingQuery(None, Decision("hold", "identity", item))
read = ListingQuery(None, None)


def setup(owner: Owner = operator) -> tuple[Listings, Mock, Mock]:
    desk = Mock(spec=ListingDesk)
    desk.operator.return_value = (owner, context.csrf)
    device = Mock(spec=Authenticator)
    device.options.return_value = {}
    device.verify.return_value = key
    return Listings(lambda: nullcontext(desk), device), desk, device


@pytest.mark.parametrize(
    "other",
    [
        replace(item, store=replace(shop, id=UUID(int=2))),
        replace(item, store=replace(shop, host="mare.localhost")),
        replace(item, store=replace(shop, revision=4)),
        replace(item, sku="OUTRA-27"),
        replace(item, id=UUID(int=303)),
        replace(item, revision=4),
        replace(item, name="Camisa Maré"),
        replace(item, unit_cents=15999),
        replace(item, sizes=("G",)),
    ],
)
def test_a_changed_listing_requires_a_new_confirmation(other: Listing) -> None:
    service, desk, device = setup()
    trial, _ = service.begin(context, request)
    desk.take_listing.return_value = trial
    with pytest.raises(AccessDenied):
        service.complete(
            context, trial.id, {}, ListingQuery(None, Decision("hold", "identity", other))
        )
    device.verify.assert_not_called()
    desk.finish_listing.assert_not_called()


def test_restrict_listing_does_not_grant_another_reason_or_a_read() -> None:
    service, desk, _ = setup()
    trial, _ = service.begin(context, request)
    desk.take_listing.return_value = trial
    for substitute in (read, ListingQuery(None, Decision("hold", "description", item))):
        with pytest.raises(AccessDenied):
            service.complete(context, trial.id, {}, substitute)
    desk.finish_listing.assert_not_called()


def test_registration_and_invalid_sessions_do_not_issue_a_listing_challenge() -> None:
    for owner, subject in (
        (replace(operator, key=None), context),
        (operator, replace(context, csrf="other")),
    ):
        service, desk, _ = setup(owner)
        with pytest.raises(AccessDenied):
            service.begin(subject, read)
        desk.issue_listing.assert_not_called()


def test_empty_page_is_allowed_but_a_counter_failure_is_not() -> None:
    service, desk, _ = setup()
    trial, _ = service.begin(context, read)
    desk.take_listing.return_value = trial
    desk.finish_listing.return_value = ListingPage([], None)
    assert service.complete(context, trial.id, {}, read) == ListingPage([], None)
    desk.finish_listing.return_value = None
    with pytest.raises(AccessDenied):
        service.complete(context, trial.id, {}, read)


def test_decisions_verify_the_current_state_and_the_reason() -> None:
    with pytest.raises(InvalidDecision):
        Decision("release", "resolved", item)
    with pytest.raises(InvalidDecision):
        Decision("hold", "description", held)
    with pytest.raises(InvalidDecision):
        Decision("hold", "resolved", item)
    with pytest.raises(InvalidDecision):
        Decision("release", "description", held)
    with pytest.raises(InvalidDecision):
        ListingQuery("aurora.localhost/ORLA-27", Decision("release", "resolved", held))
    assert Decision("release", "resolved", held).target.receipt == held.receipt
