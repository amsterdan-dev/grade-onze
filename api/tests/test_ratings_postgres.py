"""One optional vote per delivery. Nothing from a private order belongs in a shop."""

import os
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from test_direct_orders_postgres import Doc, Headers, event, fill, orders, schema, write
from test_settlements_postgres import deliver
from test_support_postgres import CENTRAL, sign

from marketplace.bootstrap.api import app
from marketplace.modules.platform.application.team_keys import Context, Key, Owner, Trial
from marketplace.modules.platform.infrastructure.passkeys import Passkeys
from marketplace.modules.platform.tests.test_stores_http import AURORA, MARE, login

pytestmark = pytest.mark.integration

challenge = "/api/rating-challenges"
complete = "/api/rating-reviews"
directory = {"decision": None, "after": None}
operator = UUID(int=605)
aurora = UUID(int=1)


def vote(shop: TestClient, buyer: TestClient, share: bool) -> str:
    headers = login(shop)
    result = shop.post(orders, json=fill(shop, headers), headers=write(headers))
    assert result.status_code == 200
    order = str(result.json()["id"])
    for name in ("issue", "capture"):
        event(shop, headers, order, name)
    auth = sign(buyer)
    path = f"/api/support/{aurora}/{order}"
    intent: Doc = {"action": "rate", "stars": 4}
    if share:
        intent["share"] = True
    assert buyer.post(path, headers=write(auth), json=intent).status_code in {403, 409}
    deliver(shop, headers, order)
    ticket = write(auth)
    for _ in range(2):
        answer = buyer.post(path, headers=ticket, json=intent)
        assert answer.status_code == 202
        assert answer.json()["stars"] == 4
    changed = intent | {"share": not share}
    assert buyer.post(path, headers=ticket, json=changed).status_code == 409
    return order


def start(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> Headers:
    def verify(
        self: Passkeys, context: Context, owner: Owner, trial: Trial, credential: Doc
    ) -> Key | None:
        if owner.actor == operator and credential == {"trial": str(trial.id)}:
            return Key(b"score-device", b"score-public-key", 0)
        return None

    monkeypatch.setattr(Passkeys, "verify", verify)
    data = {"email": "notas@example.test", "password": os.environ["MODERATOR_PASSWORD"]}
    session = client.post("/api/moderation-session", json=data, headers={"Origin": CENTRAL})
    h = {"Origin": CENTRAL, "X-CSRF-Token": session.json()["csrf"]}
    trial = client.post("/api/moderation-challenges", headers=h, json={}).json()
    answer = {"id": trial["id"], "credential": {"trial": trial["id"]}}
    result = client.post("/api/moderation-reviews", headers=h, json=answer)
    assert result.status_code == 200
    assert result.json()["stores"] == []
    return h


def prepare(client: TestClient, headers: Headers, query: Doc) -> Doc:
    response = client.post(challenge, headers=headers, json=query)
    assert response.status_code == 200
    trial = response.json()
    assert trial["mode"] == "verify"
    return {"id": trial["id"], "credential": {"trial": trial["id"]}, "query": query}


def page(client: TestClient, headers: Headers, query: Doc) -> Doc:
    intent = prepare(client, headers, query)
    result = client.post(complete, headers=headers, json=intent)
    assert result.status_code == 200
    assert result.json()["receipt"] == (intent["id"] if query["decision"] else None)
    assert client.post(complete, headers=headers, json=intent).status_code == 403
    assert "no-store" in result.headers["cache-control"]
    return dict(result.json())


def decision(target: Doc, publish: bool = True) -> Doc:
    return {
        "after": None,
        "decision": {
            "target": target,
            "action": "publish" if publish else "hold",
            "reason": "verified" if publish else "invalid",
        },
    }


def reject_cross_store_receipt(target: Doc) -> None:
    # Both the Maré store and the Aurora rating exist. Even the schema role
    # cannot write a receipt linking those two unrelated records.
    with schema.connect() as db:
        assert db.scalar(text("SELECT current_user")) == "grade_schema"
        mare = UUID(int=2)
        db.execute(text("SELECT set_config('app.store_id',:shop,true)"), {"shop": str(mare)})
        with pytest.raises(IntegrityError) as denied:
            db.execute(
                text("""
                    INSERT INTO rating_receipts(id,actor,store_id,rating,revision,decision)
                    VALUES(gen_random_uuid(),:actor,:shop,:rating,:revision,'{}')
                """),
                {
                    "actor": operator,
                    "shop": mare,
                    "rating": UUID(target["id"]),
                    "revision": target["revision"],
                },
            )
        assert getattr(denied.value.orig, "sqlstate", None) == "23503"


def test_only_shared_votes_are_moderated_and_only_approved_totals_are_public(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    public = "/api/ratings"
    empty = {"count": 0, "stars_total": 0}
    with (
        TestClient(app, base_url=AURORA) as shop,
        TestClient(app, base_url=MARE) as mare,
        TestClient(app, base_url=CENTRAL) as buyer,
        TestClient(app, base_url=CENTRAL) as client,
    ):
        assert shop.get(public).json() == empty
        assert client.get(public).status_code == 404
        assert (
            client.post(
                challenge, headers={"Origin": CENTRAL, "X-CSRF-Token": "x"}, json=directory
            ).status_code
            == 401
        )
        h = start(client, monkeypatch)
        vote(shop, buyer, False)
        assert page(client, h, directory)["items"] == []
        order = vote(shop, buyer, True)
        view = page(client, h, directory)
        assert len(view["items"]) == 1
        target = view["items"][0]
        assert target["store"]["host"] == "aurora.localhost"
        assert order not in str(view)
        assert "example.test" not in str(view)
        assert target["status"] == "pending"
        assert target["stars"] == 4
        reject_cross_store_receipt(target)
        assert shop.get(public).json() == empty
        forged = decision(target | {"stars": 5})
        assert client.post(challenge, headers=h, json=forged).status_code == 403
        query = decision(target)
        trial = prepare(client, h, query)
        different = trial | {"query": decision(target, False)}
        assert client.post(complete, headers=h, json=different).status_code == 403
        assert client.post(complete, headers=h, json=trial).status_code == 403
        approved = page(client, h, query)["items"][0]
        assert approved["status"] == "published"
        assert approved["revision"] == 2
        assert shop.get(public).json() == {"count": 1, "stars_total": 4}
        assert mare.get(public).json() == empty
        assert client.post(challenge, headers=h, json=query).status_code == 403
        held = page(client, h, decision(approved, False))["items"][0]
        assert held["status"] == "held"
        assert shop.get(public).json() == empty
        proof = prepare(client, h, decision(held))
        with schema.begin() as db:
            db.execute(
                text("DELETE FROM rating_scope WHERE actor=:actor AND store_id=:shop"),
                {"actor": operator, "shop": aurora},
            )
        try:
            assert client.post(complete, headers=h, json=proof).status_code == 401
            assert shop.get(public).json() == empty
        finally:
            with schema.begin() as db:
                db.execute(
                    text("INSERT INTO rating_scope VALUES (:actor,:shop)"),
                    {"actor": operator, "shop": aurora},
                )
