"""B2 and D1 through the public team checkout with an actual fifteen-person roster."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from secrets import token_hex
from threading import Barrier
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from marketplace.bootstrap.api import app
from marketplace.bootstrap.database import database
from marketplace.modules.platform.infrastructure.postgres import digest
from marketplace.modules.platform.tests.test_stores_http import AURORA

pytestmark = pytest.mark.integration
type Document = dict[str, Any]
schema = database("grade_schema", "MIGRATION_PASSWORD")
shop = UUID(int=1)
base = "/api/campaigns"


@dataclass(frozen=True, repr=False)
class Person:
    actor: UUID = field(default_factory=uuid4)
    session: str = field(default_factory=lambda: token_hex(32))
    csrf: str = field(default_factory=lambda: token_hex(32))

    def headers(self) -> dict[str, str]:
        return {
            "Origin": AURORA,
            "X-CSRF-Token": self.csrf,
            "Cookie": f"__Host-grade={self.session}",
        }


@dataclass(frozen=True)
class Squad:
    editor: Person
    colleague: Person
    captain: Person
    players: tuple[Person, ...]


def scope(db: Connection) -> None:
    db.execute(text("SELECT set_config('app.store_id',:shop,true)"), {"shop": str(shop)})


@pytest.fixture(scope="module")
def squad() -> Iterator[Squad]:
    """Give each participant a local session without hashing passwords in a loop."""
    team = Squad(
        Person(UUID(int=101)), Person(), Person(UUID(int=401)), tuple(Person() for _ in range(15))
    )
    created = (*team.players, team.colleague)
    people = (*created, team.editor, team.captain)
    with schema.begin() as db:
        scope(db)
        db.execute(
            text("""
                INSERT INTO members(store_id,actor,email,password_hash,can_edit)
                SELECT store_id,:id,:address,password_hash,:edit FROM members
                WHERE store_id=:shop AND actor=:captain
            """),
            [
                {
                    "shop": shop,
                    "id": person.actor,
                    "address": f"jogo-{person.actor.hex}@example.test",
                    "edit": person is team.colleague,
                    "captain": team.captain.actor,
                }
                for person in created
            ],
        )
        db.execute(
            text("INSERT INTO demo_buyers(store_id,actor) VALUES(:shop,:actor)"),
            [{"shop": shop, "actor": person.actor} for person in team.players],
        )
        db.execute(
            text("INSERT INTO catalog_publishers(store_id,actor) VALUES(:shop,:actor)"),
            {"shop": shop, "actor": team.colleague.actor},
        )
        db.execute(
            text("""
                INSERT INTO sessions(store_id,actor,token,csrf) VALUES(:shop,:actor,:proof,:csrf)
            """),
            [
                {
                    "shop": shop,
                    "actor": person.actor,
                    "proof": digest(person.session),
                    "csrf": person.csrf,
                }
                for person in people
            ],
        )
    try:
        yield team
    finally:
        # Receipts must keep their original owners and audit trail for restore.
        with schema.begin() as db:
            scope(db)
            db.execute(
                text("DELETE FROM sessions WHERE store_id=:shop AND token=:proof"),
                [{"shop": shop, "proof": digest(person.session)} for person in people],
            )
            db.execute(
                text("DELETE FROM catalog_publishers WHERE store_id=:shop AND actor=:editor"),
                {"shop": shop, "editor": team.colleague.actor},
            )
            db.execute(
                text("DELETE FROM demo_buyers WHERE store_id=:shop AND actor=:actor"),
                [{"shop": shop, "actor": person.actor} for person in team.players],
            )
            db.execute(
                text("""
                    UPDATE members SET active=false,can_edit=false
                    WHERE store_id=:shop AND actor=:actor
                """),
                [{"shop": shop, "actor": person.actor} for person in created],
            )


def post(
    client: TestClient,
    person: Person,
    path: str,
    body: Document,
    key: UUID | None = None,
    expected: int = 200,
) -> Document:
    headers = person.headers() | {"Idempotency-Key": str(key or uuid4())}
    response = client.post(path, headers=headers, json=body)
    assert response.status_code == expected
    data: Document = response.json()
    return data


def read(client: TestClient, person: Person, path: str) -> Document:
    response = client.get(path, headers=person.headers())
    assert response.status_code == 200
    data: Document = response.json()
    return data


def campaign(
    client: TestClient, team: Squad, *, policy: str = "joint", minimum: int = 10
) -> tuple[str, tuple[str, ...]]:
    proposal = {
        "team": "Futebol do bairro",
        "captain_email": "ana@example.test",
        "closes_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
        "model": "Orla",
        "profile": "shirts",
        "minimum": minimum,
        "art_policy": policy,
        "exclusive": True,
        "prices": {"blue": 10_000, "white": 10_000},
        "art": {"blue": "Titular", "white": "Treino"},
    }
    created = post(client, team.editor, base, proposal)
    path = f"{base}/{created['id']}"
    accepted = post(client, team.captain, path + "/actions", {"action": "accept", "revision": 1})
    assert accepted["phase"] == "open"
    assert accepted["grid_revision"] == 0
    members = tuple(uuid4() for _ in team.players)
    # Invitations are exercised separately. Here every player has already joined.
    with schema.begin() as db:
        scope(db)
        db.execute(
            text("""
                INSERT INTO campaign_members(store_id,campaign_id,id,actor)
                VALUES(:shop,:campaign,:member,:actor)
            """),
            [
                {
                    "shop": shop,
                    "campaign": UUID(created["id"]),
                    "member": member,
                    "actor": person.actor,
                }
                for person, member in zip(team.players, members, strict=True)
            ],
        )
    return path, tuple(map(str, members))


def buy(client: TestClient, player: Person, path: str, member: str, number: int) -> Document:
    sizes = {"blue": "M"}
    if number <= 9 or number == 15:
        sizes["white"] = "G"
    uniform = {
        "registration_id": member,
        "revision": 0,
        "choice": {"name": "Atleta", "role": "player", "number": number, "sizes": sizes},
    }
    selected = post(client, player, path + "/uniform", uniform)
    assert selected["grid_revision"] == number - 1
    terms = {"action": "order", "registration_id": member, "revision": selected["member_revision"]}
    ordered = post(client, player, path + "/actions", terms)
    assert ordered["grid_revision"] == number - 1
    charge = {"action": "event", "registration_id": member, "event": "issue"}
    pending = post(client, player, path + "/actions", charge)
    assert pending["grid_revision"] == number - 1
    assert pending["receipts"][0]["payment"]["captured_cents"] == 0
    notice = charge | {"event": "capture"}
    key = uuid4()
    paid = post(client, player, path + "/actions", notice, key)
    assert paid["grid_revision"] == number
    assert len(paid["receipts"]) == 1
    assert paid["receipts"][0]["payment"]["captured_cents"] == len(sizes) * 10_000
    if number == 15:
        for replay in (key, uuid4()):
            result = post(client, player, path + "/actions", notice, replay)
            assert result["grid_revision"] == number
            assert result["counts"] == {"blue": 15, "white": 10}
            assert result["receipts"] == paid["receipts"]
    return paid


def dispute_one_white(team: Squad, path: str, request: Document) -> tuple[Person, UUID]:
    barrier = Barrier(2, timeout=10)

    def compete(staff: Person) -> tuple[Person, UUID, int]:
        with TestClient(app, base_url=AURORA) as client:
            before = read(client, staff, path)
            assert before["counts"] == {"blue": 15, "white": 10}
            key = uuid4()
            headers = staff.headers() | {"Idempotency-Key": str(key)}
            barrier.wait()
            response = client.post(path + "/actions", headers=headers, json=request)
            return staff, key, response.status_code

    with ThreadPoolExecutor(2) as pool:
        decisions = list(pool.map(compete, (team.editor, team.colleague)))
    assert sorted(code for _, _, code in decisions) == [200, 409]
    return next((staff, key) for staff, key, code in decisions if code == 200)


@pytest.mark.parametrize(
    ("group", "blue", "white"), [("blue", 14, 10), ("white", 15, 9), (None, 15, 10)]
)
def test_b2_d1_the_grid_changes_once_even_when_the_adjustment_response_is_lost(
    squad: Squad, group: str | None, blue: int, white: int
) -> None:
    with TestClient(app, base_url=AURORA) as client:
        path, members = campaign(client, squad)
        for number, player in enumerate(squad.players, start=1):
            buy(client, player, path, members[number - 1], number)
        member = members[-1]
        player = squad.players[-1]
        actions = path + "/actions"
        start = read(client, squad.editor, path)
        assert len(start["receipts"]) == 15
        assert not start["blocked"]
        assert start["missing"] == {"blue": 0, "white": 0}
        order = next(item for item in start["receipts"] if item["member_id"] == member)
        lines = {line["group"]: line["id"] for line in order["lines"]}
        command: Document = {"action": "adjust", "registration_id": member, "amount_cents": 10_000}
        if group is not None:
            command["line_id"] = lines[group]
        post(client, squad.captain, actions, command, expected=403)
        if group == "white":
            staff, key = dispute_one_white(squad, path, command)
        else:
            staff, key = squad.editor, uuid4()
            post(client, staff, actions, command, key)
        # Discard the response, recover the same adjustment from the private statement.
        recovered = read(client, player, path)
        receipt = recovered["receipts"][0]
        assert recovered["blocked"]
        assert receipt["payment"]["pending_cents"] == 10_000
        (claim,) = receipt["payment"]["adjustments"]
        assert claim["line_id"] == command.get("line_id")
        assert claim["reason"] == ("discount" if group is None else "cancel")
        replay = post(client, staff, actions, command, key)
        post(client, staff, actions, command | {"amount_cents": 1}, key, 409)
        notice = {
            "action": "event",
            "event": "refund",
            "registration_id": member,
            "adjustment_id": claim["id"],
        }
        event = uuid4()
        confirmed = post(client, staff, actions, notice, event)
        again = post(client, staff, actions, notice, event)
        repeated = post(client, staff, actions, notice)
        public = read(client, squad.captain, path)
        for state in (recovered, replay, confirmed, again, repeated, public):
            assert state["counts"] == {"blue": blue, "white": white}
            assert state["missing"] == {"blue": 0, "white": 10 - white}
            assert state["grid_revision"] == 15 + int(group is not None)
        assert public["receipts"] == []
        assert not public["blocked"]
        final = read(client, player, path)["receipts"][0]
        assert final["payment"]["refunded_cents"] == 10_000
        assert final["payment"]["pending_cents"] == 0
        assert len(final["payment"]["adjustments"]) == 1
        assert [line["group"] for line in final["lines"] if line["cancelled"]] == (
            [] if group is None else [group]
        )
