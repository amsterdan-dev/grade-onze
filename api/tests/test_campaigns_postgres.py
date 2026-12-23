"""The captain, athletes and store editor use distinct authenticated sessions."""

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from marketplace.bootstrap.api import app
from marketplace.bootstrap.database import database
from marketplace.modules.platform.tests.test_stores_http import AURORA, MARE

pytestmark = pytest.mark.integration
type Data = dict[str, Any]
BASE = "/api/campaigns"


class User:
    def __init__(self, email: str, origin: str = AURORA) -> None:
        self.client = TestClient(app, base_url=origin)
        response = self.client.post(
            "/api/session",
            headers={"Origin": origin},
            json={"email": email + "@example.test", "password": os.environ["DEMO_PASSWORD"]},
        )
        assert response.status_code == 200
        self.headers = {"Origin": origin, "X-CSRF-Token": response.json()["csrf"]}

    def read(self, team: str = "", code: int = 200) -> Data:
        response = self.client.get(BASE + ("/" + team if team else ""), headers=self.headers)
        assert response.status_code == code
        return dict(response.json())

    def send(self, body: Data, team: str = "", *, key: str = "", code: int = 200) -> Data:
        suffix = "/actions" if "action" in body else "/uniform"
        url = BASE + ("/" + team + suffix if team else "")
        response = self.client.post(
            url, headers=self.headers | {"Idempotency-Key": key or str(uuid4())}, json=body
        )
        assert response.status_code == code
        return dict(response.json())


@pytest.fixture(scope="module")
def users() -> Iterator[tuple[User, User, User, User]]:
    group = User("lia"), User("ana"), User("bia"), User("ana", MARE)
    yield group
    for person in group:
        person.client.close()


def offer(minimum: int = 1) -> Data:
    return {
        "team": "Futebol da Barra",
        "captain_email": "ana@example.test",
        "model": "Orla",
        "profile": "shirts",
        "exclusive": True,
        "minimum": minimum,
        "art": {"blue": "Mar", "white": "Sol"},
        "prices": {"blue": 10000, "white": 10000},
        "closes_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
    }


def expire(team: str) -> None:
    with database("grade_schema", "MIGRATION_PASSWORD").begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(UUID(int=1))})
        db.execute(
            text("""
            UPDATE campaigns SET closes_at=clock_timestamp()-interval '1 second' WHERE id=:team
        """),
            {"team": UUID(team)},
        )


def selection(member: str, number: int = 10, revision: int = 0) -> Data:
    return {
        "registration_id": member,
        "revision": revision,
        "choice": {
            "number": number,
            "name": "  ana  sa ",
            "role": "player",
            "sizes": {"blue": "G", "white": "P"},
        },
    }


type Users = tuple[User, User, User, User]


def test_accepted_revision_invitation_and_private_session(users: Users) -> None:
    store, ana, bia, mare = users
    key = str(uuid4())
    proposal = offer()
    ana.send(proposal, code=403)
    store.send(proposal | {"prices": {"blue": 10}}, code=422)
    first = store.send(proposal, key=key)
    team = first["id"]
    assert store.send(proposal, key=key)["id"] == team
    store.send(proposal | {"model": "Vento"}, key=key, code=409)
    assert not any(i["id"] == team for i in bia.read()["items"])
    bia.read(team, 403)
    mare.read(team, 403)
    store.send({"action": "revise", "revision": 1, "proposal": proposal | {"model": "Brisa"}}, team)
    ana.send({"action": "accept", "revision": 1}, team, code=409)
    accepted = ana.send({"action": "accept", "revision": 2}, team)
    assert accepted["model"] == "Brisa"
    assert accepted["accepted_at"]
    store.send({"action": "revise", "revision": 2, "proposal": proposal}, team, code=409)
    invitation = {"action": "invite", "email": "bia@example.test"}
    invited = ana.send(invitation, team)["invitations"][0]
    preview = bia.read(team)
    assert preview["invited"]
    assert not preview["roster"]
    assert not preview["receipts"]
    ana.send({"action": "revoke", "invitation_id": invited["id"]}, team)
    bia.send({"action": "join"}, team, code=403)
    ana.send(invitation, team)
    bia.send({"action": "join", "invitation_id": invited["id"]}, team, code=403)
    player = bia.send({"action": "join"}, team)
    assert player["registration_id"] != accepted["registration_id"]
    bia.send(invitation, team, code=403)
    wrong = ana.client.get(BASE + "/" + team, headers=ana.headers | {"X-CSRF-Token": "invalid"})
    assert wrong.status_code == 403
    expire(team)
    ana.send(selection(accepted["registration_id"]), team, code=409)


def test_same_number_race_with_two_shirts_and_release(users: Users) -> None:
    store, ana, bia, _ = users
    team = store.send(offer())["id"]
    captain = ana.send({"action": "accept", "revision": 1}, team)["registration_id"]
    ana.send({"action": "invite", "email": "bia@example.test"}, team)
    athlete = bia.send({"action": "join"}, team)["registration_id"]
    barrier = Barrier(2)

    def run(item: tuple[User, str]) -> tuple[int, Data]:
        player, member = item
        barrier.wait(timeout=5)
        response = player.client.post(
            BASE + "/" + team + "/uniform",
            headers=player.headers | {"Idempotency-Key": str(uuid4())},
            json=selection(member),
        )
        return response.status_code, response.json()

    pairs = [(ana, captain), (bia, athlete)]
    with ThreadPoolExecutor(2) as pool:
        result = list(pool.map(run, pairs))
    assert sorted(status for status, _ in result) == [200, 409]
    winner = next(i for i, (status, _) in enumerate(result) if status == 200)
    assert result[1 - winner][1]["code"] == "number_taken"
    assert result[winner][1]["choice"]["name"] == "ANA SA"
    loser, second = pairs[1 - winner]
    assert 10 not in loser.read(team)["available_numbers"]
    assert "ANA SA" not in str(loser.read(team))
    player, first = pairs[winner]
    released = player.send({"action": "release", "registration_id": first, "revision": 1}, team)
    assert released["choice"] is None
    assert released["member_revision"] == 2
    assert len(loser.send(selection(second), team)["roster"]) == 1


def test_under_minimum_compensates_until_every_refund_is_confirmed(users: Users) -> None:
    store, ana, bia, _ = users
    team = store.send(offer(2))["id"]
    member = ana.send({"action": "accept", "revision": 1}, team)["registration_id"]
    ana.send({"action": "invite", "email": "bia@example.test"}, team)
    other = bia.send({"action": "join"}, team)["registration_id"]
    bia.send(selection(other, 11), team)
    ana.send(selection(member), team)
    order = {"action": "order", "registration_id": member, "revision": 1}
    ana.send(order, team)
    event = {"action": "event", "registration_id": member}
    ana.send(event | {"event": "issue"}, team)
    paid = ana.send(event | {"event": "capture"}, team)
    assert paid["counts"] == {"blue": 1, "white": 1}
    assert paid["grid_revision"] == 1
    assert not bia.read(team)["receipts"]
    store.send({"action": "close"}, team, code=409)
    expire(team)
    closed = store.send({"action": "close"}, team)
    assert closed["phase"] == "refunding"
    assert closed["blocked"]
    assert closed["grid_revision"] == 2
    assert closed["counts"] == {"blue": 0, "white": 0}
    first, second = closed["receipts"][0]["payment"]["adjustments"]
    request = event | {"adjustment_id": first["id"]}
    store.send(request | {"event": "fail_refund"}, team)
    pending = store.send({"action": "close"}, team)
    assert pending["phase"] == "refunding"
    assert len(pending["receipts"][0]["payment"]["adjustments"]) == 2
    store.send(request | {"event": "retry"}, team)
    store.send(request | {"event": "refund"}, team)
    key = str(uuid4())
    command = event | {"adjustment_id": second["id"], "event": "refund"}
    final = store.send(command, team, key=key)
    assert final["phase"] == "cancelled"
    assert not final["blocked"]
    assert final["receipts"][0]["payment"]["refunded_cents"] == 20000
    assert store.send(command, team, key=key)["grid_revision"] == 2
    assert final["roster"] == []


def test_parallel_first_choices_return_complete_rosters(
    users: Users, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Pause right before the number read, after the first view has read the choices.
    from threading import Event

    from marketplace.modules.campaigns.infrastructure.roster import Roster

    store, ana, bia, _ = users
    team = store.send(offer())["id"]
    captain = ana.send({"action": "accept", "revision": 1}, team)["registration_id"]
    ana.send({"action": "invite", "email": "bia@example.test"}, team)
    athlete = bia.send({"action": "join"}, team)["registration_id"]
    waiting, continued = Event(), Event()
    numbers = Roster.numbers

    def pause(repo: Roster) -> dict[UUID, int]:
        if not waiting.is_set():
            waiting.set()
            assert continued.wait(timeout=8)
        return numbers(repo)

    monkeypatch.setattr(Roster, "numbers", pause)
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(ana.send, selection(captain, 10), team)
        try:
            assert waiting.wait(timeout=5)
            second = bia.send(selection(athlete, 11), team)
        finally:
            continued.set()
        assert [seat["number"] for seat in first.result()["roster"]] == [10]
        assert [seat["number"] for seat in second["roster"]] == [10, 11]
    assert ana.read(team)["member_revision"] == 1


def test_joint_refund_uses_the_balance_left_after_a_pending_discount(users: Users) -> None:
    store, ana, _, _ = users
    team = store.send(offer(2))["id"]
    member = ana.send({"action": "accept", "revision": 1}, team)["registration_id"]
    ana.send(selection(member), team)
    ana.send({"action": "order", "registration_id": member, "revision": 1}, team)
    event = {"action": "event", "registration_id": member}
    ana.send(event | {"event": "issue"}, team)
    ana.send(event | {"event": "capture"}, team)
    store.send({"action": "adjust", "amount_cents": 3000, "registration_id": member}, team)
    expire(team)
    closed = store.send({"action": "close"}, team)
    assert closed["phase"] == "refunding"
    assert closed["blocked"]
    assert closed["counts"] == {"blue": 0, "white": 0}
    adjustments = closed["receipts"][0]["payment"]["adjustments"]
    assert sorted(m["amount_cents"] for m in adjustments) == [3000, 7000, 10000]
    for adjustment in adjustments:
        closed = store.send(event | {"event": "refund", "adjustment_id": adjustment["id"]}, team)
    assert closed["phase"] == "cancelled"
