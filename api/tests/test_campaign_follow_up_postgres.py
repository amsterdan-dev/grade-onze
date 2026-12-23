"""Two registrations can share a timestamp and a shirt number, never a receipt."""

from uuid import UUID

import pytest
from sqlalchemy import text
from test_campaigns_postgres import Users, offer, selection
from test_campaigns_postgres import users as users
from test_team_sales_postgres import schema, scope, shop

pytestmark = pytest.mark.integration


def test_follow_up_is_limited_to_the_captain_and_uses_a_stable_seat(users: Users) -> None:
    store, ana, bia, mare = users
    team = store.send(offer() | {"exclusive": False})["id"]
    captain = ana.send({"action": "accept", "revision": 1}, team)["registration_id"]
    ana.send({"action": "invite", "email": "bia@example.test"}, team)
    assert bia.read(team)["follow_up"] == []
    player = bia.send({"action": "join"}, team)["registration_id"]
    with schema.begin() as db:
        scope(db, shop)
        db.execute(
            text("""
                UPDATE campaign_members SET joined_at=transaction_timestamp()
                WHERE store_id=:shop AND campaign_id=:team
            """),
            {"shop": shop, "team": UUID(team)},
        )
    position = 1 if UUID(player) < UUID(captain) else 2
    ana.send(selection(captain), team)
    assert ana.read(team)["follow_up"][position - 1] == {
        "seat": position,
        "number": None,
        "next_step": "choose_uniform",
    }
    assert bia.send(selection(player), team)["follow_up"] == []
    assert ana.read(team)["follow_up"] == [
        {"seat": index, "number": 10, "next_step": "place_order"} for index in (1, 2)
    ]
    bia.send({"action": "order", "registration_id": player, "revision": 1}, team)
    event = {"action": "event", "registration_id": player}
    bia.send(event | {"event": "issue"}, team)
    pending = ana.read(team)
    assert pending["follow_up"][position - 1] == {
        "seat": position,
        "number": 10,
        "next_step": "check_order",
    }
    assert pending["receipts"] == []
    assert player not in str(pending)
    assert store.read(team)["follow_up"] == []
    mare.read(team, code=403)
    assert bia.send(event | {"event": "capture"}, team)["follow_up"] == []
    assert ana.read(team)["follow_up"] == [
        {"seat": 3 - position, "number": 10, "next_step": "place_order"}
    ]
    store.send({"action": "adjust", "registration_id": player, "amount_cents": 123}, team)
    assert ana.read(team)["follow_up"][position - 1] == {
        "seat": position,
        "number": 10,
        "next_step": "store_review",
    }
