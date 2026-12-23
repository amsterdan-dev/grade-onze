"""Expiring one player's charge must never release another player's number."""

from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_campaigns_postgres import User, offer, selection

from marketplace.bootstrap.api import engine
from marketplace.bootstrap.database import database
from marketplace.modules.campaigns.infrastructure.roster import Roster
from marketplace.modules.platform.infrastructure.postgres import digest

pytestmark = pytest.mark.integration
type People = tuple[User, User, User]
shop = UUID(int=1)


@pytest.fixture(scope="module")
def people() -> Iterator[People]:
    parties = User("lia"), User("ana"), User("bia")
    try:
        yield parties
    finally:
        for party in parties:
            party.client.close()


def open_order(people: People) -> tuple[str, str, str]:
    store, captain, player = people
    team = store.send(offer())["id"]
    other = captain.send({"action": "accept", "revision": 1}, team)["registration_id"]
    captain.send({"action": "invite", "email": "bia@example.test"}, team)
    member = player.send({"action": "join"}, team)["registration_id"]
    player.send(selection(member, 10), team)
    player.send({"action": "order", "registration_id": member, "revision": 1}, team)
    return team, member, other


def release_denied(party: User, team: str, member: str) -> None:
    with engine.begin() as db:
        db.execute(
            text("""
                SELECT set_config('app.store_id',:shop,true),
                    set_config('app.purchase_session',:proof,true)
            """),
            {"shop": str(shop), "proof": digest(party.client.cookies["__Host-grade"])},
        )
        with pytest.raises(DBAPIError) as failure, db.begin_nested():
            Roster(db, shop, UUID(team)).release(UUID(member))
        assert getattr(failure.value.orig, "sqlstate", None) == "42501"


@pytest.mark.parametrize("dispatch", [None, "issue", "timeout"])
def test_unpaid_expiry_frees_the_ten_without_any_store_intervention(
    people: People, dispatch: str | None
) -> None:
    store, captain, player = people
    team, member, other = open_order(people)
    event = {"action": "event", "registration_id": member}
    if dispatch:
        player.send(event | {"event": dispatch}, team)
    release_denied(player, team, member)
    release_denied(store, team, member)
    assert 10 not in captain.read(team)["available_numbers"]
    captain.send(selection(other, 10), team, code=409)

    key = str(uuid4())
    expired = player.send(event | {"event": "expire"}, team, key=key)
    assert expired["receipts"][0]["payment"]["status"] == "expired"
    assert expired["roster"] == []
    assert expired["grid_revision"] == 0
    assert 10 in captain.read(team)["available_numbers"]
    replacement = captain.send(selection(other, 10), team)
    assert replacement["roster"] == [{"number": 10, "role": "player", "mine": True}]

    player.send(event | {"event": "expire"}, team, key=key)
    player.send(event | {"event": "expire"}, team)
    if dispatch:
        late = player.send(event | {"event": "capture"}, team)
        assert late["receipts"][0]["payment"]["status"] == "resolution"
        assert late["counts"] == {"blue": 0, "white": 0}
    assert captain.read(team)["roster"] == replacement["roster"]
    with database("grade_schema", "MIGRATION_PASSWORD").begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(shop)})
        record = db.execute(
            text("""
                SELECT reason,released_by FROM roster_assignments
                WHERE store_id=:shop AND campaign_id=:team AND member_id=:member
            """),
            {"shop": shop, "team": UUID(team), "member": UUID(member)},
        ).one()
        assert record.reason == "expired"
        assert record.released_by == UUID(int=402)


def test_expiry_cannot_free_a_paid_disputed_or_unsettled_number(people: People) -> None:
    store, captain, player = people
    team, member, _ = open_order(people)
    event = {"action": "event", "registration_id": member}
    player.send(event | {"event": "timeout"}, team)
    player.send(event | {"event": "reconcile"}, team)
    paid = player.send(event | {"event": "capture"}, team)
    player.send(event | {"event": "expire"}, team)
    release_denied(player, team, member)
    store.send(event | {"event": "dispute"}, team)
    release_denied(store, team, member)
    store.send(event | {"event": "release_dispute"}, team)
    for line in paid["receipts"][0]["lines"]:
        store.send(
            {
                "action": "adjust",
                "registration_id": member,
                "line_id": line["id"],
                "amount_cents": line["unit_cents"],
            },
            team,
        )
    release_denied(player, team, member)
    release_denied(store, team, member)
    assert 10 not in captain.read(team)["available_numbers"]
