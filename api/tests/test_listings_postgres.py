import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import TypedDict
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from marketplace.bootstrap.api import app
from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.team_keys import Context, Key, Owner, Trial
from marketplace.modules.platform.infrastructure.passkeys import Passkeys
from marketplace.modules.platform.tests.test_stores_http import AURORA, MARE, login

pytestmark = pytest.mark.integration
schema = database("grade_schema", "MIGRATION_PASSWORD")
central = "https://central.localhost"
challenge = "/api/listing-challenges"
review = "/api/listing-reviews"
actor = UUID(int=502)
operator = "catalogo@example.test"
sku = "MANTO-27"
products = "/api/catalog/items"
item = products + "/" + sku
orders = "/api/demo-purchases"
private_name = "Rascunho reservado ao vendedor"
directory = {"after": None, "decision": None}
type Headers = dict[str, str]
type Document = dict[str, object]


class Shop(TypedDict):
    host: str


class Listing(TypedDict):
    id: str
    store: Shop
    name: str
    revision: int
    sku: str
    unit_cents: int
    held: bool
    receipt: str | None
    reason: str | None


def test_store_accounts_cannot_issue_listing_challenges() -> None:
    with TestClient(app, base_url=AURORA) as seller:
        commercial = login(seller)
        assert seller.post(challenge, headers=commercial, json=directory).status_code == 404
        headers = commercial | {"Origin": central}
        denied = seller.post(central + challenge, headers=headers, json=directory)
        assert denied.status_code == 401
        assert "no-store" in denied.headers["cache-control"]
        foreign = seller.post(central + challenge, headers=commercial, json=directory)
        assert foreign.status_code == 403


def install_operator(monkeypatch: pytest.MonkeyPatch) -> None:
    # Only the WebAuthn device is simulated. The session, registration, binding of
    # the challenge to the reviewed data, and consumption go through the HTTP API.
    def verify(
        self: Passkeys, context: Context, owner: Owner, trial: Trial, credential: Document
    ) -> Key | None:
        if owner.actor != actor or context.origin != central:
            return None
        if credential != {"trial": str(trial.id)}:
            return None
        return Key(b"listing-device", b"fixture-listing-public-key", 0)

    monkeypatch.setattr(Passkeys, "verify", verify)
    with schema.begin() as db:
        db.execute(
            text("""
                INSERT INTO moderators(actor,email,password_hash)
                SELECT :actor,:email,password_hash FROM moderators
                WHERE email='operadora@example.test'
            """),
            {"actor": actor, "email": operator},
        )
        db.execute(
            text("""
                INSERT INTO listing_scope(actor,store_id)
                SELECT :actor,store_id FROM store_hosts
                WHERE host IN ('aurora.localhost','mare.localhost')
            """),
            {"actor": actor},
        )


def sign_in(client: TestClient) -> Headers:
    reply = client.post(
        "/api/moderation-session",
        json={"email": operator, "password": os.environ["MODERATOR_PASSWORD"]},
        headers={"Origin": central},
    )
    assert reply.status_code == 200
    return {"Origin": central, "X-CSRF-Token": reply.json()["csrf"]}


def register(client: TestClient, headers: Headers) -> None:
    assert client.post(challenge, headers=headers, json=directory).status_code == 403
    trial = client.post("/api/moderation-challenges", headers=headers, json={}).json()
    assert trial["mode"] == "register"
    reply = client.post(
        "/api/moderation-reviews",
        headers=headers,
        json={"id": trial["id"], "credential": {"trial": trial["id"]}},
    )
    assert reply.status_code == 200
    assert reply.json()["status"] == "registered"


def prepare(client: TestClient, headers: Headers, query: Document) -> Document:
    response = client.post(challenge, headers=headers, json=query)
    assert response.status_code == 200
    trial = response.json()
    assert trial["mode"] == "verify"
    assert trial["options"]["userVerification"] == "required"
    return {"id": trial["id"], "credential": {"trial": trial["id"]}, "query": query}


def confirm(client: TestClient, headers: Headers, answer: Document) -> Document:
    reply = client.post(review, json=answer, headers=headers)
    assert reply.status_code == 200
    assert "no-store" in reply.headers["cache-control"]
    result: Document = reply.json()
    assert set(result) == {"items", "next_after", "receipt"}
    assert private_name not in reply.text
    return result


def find(client: TestClient, headers: Headers, host: str) -> Listing | None:
    # Calling another page replaces the signed selection. Return on the exact
    # page of the desired item, regardless of the order of the integration tests.
    seen: set[str] = set()
    query: Document = {"after": None, "decision": None}
    while True:
        page = confirm(client, headers, prepare(client, headers, query))
        assert page["receipt"] is None
        rows = page["items"]
        assert isinstance(rows, list)
        assert len(rows) <= 12
        for target in rows:
            assert "draft" not in target
            if target["sku"] == sku and target["store"]["host"] == host:
                selected: Listing = target
                return selected
        cursor = page["next_after"]
        if cursor is None:
            return None
        assert isinstance(cursor, str)
        assert cursor not in seen
        seen.add(cursor)
        query["after"] = cursor


def decision(target: Listing, reason: str = "description") -> Document:
    action = "release" if target["held"] else "hold"
    return {"after": None, "decision": {"target": target, "action": action, "reason": reason}}


def fresh(headers: Headers) -> Headers:
    return headers | {"Idempotency-Key": str(uuid4())}


def publish(client: TestClient, headers: Headers) -> None:
    first = {
        "sku": sku,
        "sizes": ["M", "GG"],
        "entry": {"name": "Camisa de viagem", "unit_cents": 13500},
    }
    assert client.post(products, headers=fresh(headers), json=first).status_code == 200
    command = {"revision": 1, "action": "publish", "entry": None}
    assert client.post(item, headers=fresh(headers), json=command).status_code == 200


def public(client: TestClient) -> Document | None:
    reply = client.get("/api/collection", params={"after": "MANTO-26"})
    assert reply.status_code == 200
    assert private_name not in reply.text
    rows: list[Document] = reply.json()["items"]
    return next((row for row in rows if row["sku"] == sku), None)


def repricing(client: TestClient, headers: Headers) -> None:
    for action, entry in (
        ("save", {"name": "Camisa de viagem", "unit_cents": 14300}),
        ("publish", None),
        ("save", {"name": private_name, "unit_cents": 12345}),
    ):
        current = client.get(item, headers=headers).json()
        change = {"revision": current["revision"], "action": action, "entry": entry}
        assert client.post(item, headers=fresh(headers), json=change).status_code == 200


def reject_substitution(client: TestClient, headers: Headers) -> Listing:
    other = find(client, headers, "mare.localhost")
    target = find(client, headers, "aurora.localhost")
    assert target is not None
    assert other is not None
    assert target["id"] != other["id"]
    assert target["sku"] == other["sku"] == sku
    assert target["unit_cents"] == other["unit_cents"] == 13500
    invalid = decision(target, "resolved")
    assert client.post(challenge, headers=headers, json=invalid).status_code == 422

    proof = prepare(client, headers, decision(target))
    changed = proof | {"query": decision(other)}
    assert client.post(review, headers=headers, json=changed).status_code == 403
    assert client.post(review, headers=headers, json=proof).status_code == 403
    proof = prepare(client, headers, decision(target))
    wrong_key = proof | {"credential": {"trial": str(uuid4())}}
    assert client.post(review, headers=headers, json=wrong_key).status_code == 403
    assert client.post(review, headers=headers, json=proof).status_code == 403
    return target


def hold_and_release(desk: TestClient, headers: Headers, shop: TestClient, seller: Headers) -> None:
    old = reject_substitution(desk, headers)
    stale = prepare(desk, headers, decision(old))
    repricing(shop, seller)
    assert desk.post(review, headers=headers, json=stale).status_code == 403
    assert desk.post(challenge, headers=headers, json=decision(old)).status_code == 403
    target = find(desk, headers, "aurora.localhost")
    assert target is not None
    assert target["revision"] > old["revision"]
    assert target["unit_cents"] == 14300
    assert target["name"] == "Camisa de viagem"
    offer = public(shop)
    assert offer is not None
    assert offer["id"] == target["id"]
    order = {
        "sku": sku,
        "offer_id": target["id"],
        "revision": target["revision"],
        "size": "GG",
        "quantity": 2,
    }
    intent = fresh(seller)
    receipt = shop.post(orders, headers=intent, json=order)
    assert receipt.status_code == 200
    assert receipt.json()["total_cents"] == 28600
    current = shop.get(item, headers=seller).json()
    proof = prepare(desk, headers, decision(target))
    result = confirm(desk, headers, proof)
    assert result["receipt"] == proof["id"]
    assert desk.post(review, headers=headers, json=proof).status_code == 403
    assert public(shop) is None
    blocked = shop.get(item, headers=seller).json()
    assert blocked["held"]
    assert blocked["published"] is None
    assert blocked["revision"] == current["revision"] + 1
    assert blocked["draft"] == {"name": private_name, "unit_cents": 12345}
    page = shop.get(products, headers=seller, params={"after": "MANTO-26"}).json()
    assert blocked in page["items"]
    action = {"action": "publish", "revision": blocked["revision"], "entry": None}
    assert shop.post(item, headers=fresh(seller), json=action).status_code == 409
    assert shop.post(orders, headers=fresh(seller), json=order).status_code == 409
    assert shop.post(orders, headers=intent, json=order).json() == receipt.json()

    held = find(desk, headers, "aurora.localhost")
    assert held is not None
    assert held["held"]
    assert held["reason"] == "description"
    assert held["receipt"] == result["receipt"]
    assert held["revision"] == target["revision"] + 1
    release = prepare(desk, headers, decision(held, "resolved"))
    assert confirm(desk, headers, release)["receipt"] == release["id"]
    assert desk.post(review, headers=headers, json=release).status_code == 403
    assert public(shop) is None
    assert find(desk, headers, "aurora.localhost") is None
    assert shop.get(item, headers=seller).json() == blocked | {
        "held": False,
        "revision": blocked["revision"] + 1,
    }


def revoke(client: TestClient, headers: Headers) -> None:
    target = find(client, headers, "mare.localhost")
    assert target is not None
    assert not target["held"]
    command = decision(target, "identity")
    proof = prepare(client, headers, command)
    params = {"actor": actor, "store": UUID(int=2)}
    with schema.begin() as db:
        db.execute(text("DELETE FROM listing_scope WHERE actor=:actor AND store_id=:store"), params)
    assert client.post(review, headers=headers, json=proof).status_code == 401
    restricted = sign_in(client)
    assert find(client, restricted, "mare.localhost") is None
    assert client.post(challenge, headers=restricted, json=command).status_code == 403
    with schema.begin() as db:
        db.execute(text("INSERT INTO listing_scope(actor,store_id) VALUES (:actor,:store)"), params)
    assert client.post(challenge, headers=restricted, json=directory).status_code == 401


def contend(first: TestClient, second: TestClient) -> None:
    clients = [first, second]
    sessions = [sign_in(client) for client in clients]
    target = find(first, sessions[0], "mare.localhost")
    assert target is not None
    assert not target["held"]
    command = decision(target, "identity")
    # The second session has the same operator, but has not yet seen the listing.
    assert second.post(challenge, headers=sessions[1], json=command).status_code == 403
    assert find(second, sessions[1], "mare.localhost") == target
    proofs = [prepare(client, sessions[i], command) for i, client in enumerate(clients)]
    barrier = Barrier(2, timeout=15)

    def hold(index: int) -> int:
        barrier.wait()
        response = clients[index].post(review, headers=sessions[index], json=proofs[index])
        return response.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(hold, [0, 1]))
    assert sorted(results) == [200, 403]
    held = find(first, sessions[0], "mare.localhost")
    assert held is not None
    assert held["held"]
    assert held["reason"] == "identity"
    assert held["receipt"] == proofs[results.index(200)]["id"]
    # Leave a pending release. Recovery must remove the challenge, but preserve the hold.
    prepare(first, sessions[0], decision(held, "resolved"))


def test_reviews_bind_one_shop_and_public_revision_and_preserve_existing_purchases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_operator(monkeypatch)
    with (
        TestClient(app, base_url=central) as desk,
        TestClient(app, base_url=central) as second,
        TestClient(app, base_url=AURORA) as home,
        TestClient(app, base_url=MARE) as away,
    ):
        headers = sign_in(desk)
        register(desk, headers)
        invalid = headers | {"X-CSRF-Token": "wrong"}
        assert desk.post(challenge, headers=invalid, json=directory).status_code == 403
        a = login(home)
        response = away.post(
            "/api/session",
            headers={"Origin": MARE},
            json={"email": "rita@example.test", "password": os.environ["DEMO_PASSWORD"]},
        )
        assert response.status_code == 200
        m = {"Origin": MARE, "X-CSRF-Token": response.json()["csrf"]}
        publish(home, a)
        publish(away, m)
        original = public(away)
        assert original
        hold_and_release(desk, headers, home, a)
        assert public(away) == original
        revoke(desk, headers)
        assert public(away) == original
        contend(desk, second)
        assert public(away) is None
        state = away.get(item, headers=m).json()
        assert state["held"]
        assert state["published"] is None
        assert state["draft"] == {"name": "Camisa de viagem", "unit_cents": 13500}
