import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from marketplace.bootstrap.api import app
from marketplace.bootstrap.database import database
from marketplace.modules.platform.tests.test_stores_http import AURORA, MARE, login

pytestmark = pytest.mark.integration
catalog = "/api/catalog"
items = catalog + "/items"
collection = "/api/collection"
display = "/api/display-offer"
purchases = "/api/demo-purchases"
type Document = dict[str, object]
type Headers = dict[str, str]


def model(sku: str, amount: int = 17990) -> Document:
    return {
        "sku": sku,
        "entry": {"name": f"Camisa {sku}", "unit_cents": amount},
        "sizes": ["GG", "P", "M"],
    }


def test_distinguish_public_collection_from_private_items() -> None:
    with TestClient(app, base_url=MARE) as client:
        public = client.get(collection)
        assert public.status_code == 200
        assert "no-store" in public.headers["cache-control"]
        assert set(public.json()) == {"items", "next_after"}
        assert all(row["sku"] != "ORLA-27" for row in public.json()["items"])
        body = model("RESERVA-01")
        anon = {"Origin": MARE, "X-CSRF-Token": "bad", "Idempotency-Key": str(uuid4())}
        assert client.get(items, headers=anon).status_code == 401
        assert client.post(items, json=body, headers=anon).status_code == 401
        reader = login(client, MARE)
        assert client.get(items, headers=reader).status_code == 403
        assert client.get(items + "/RESERVA-01", headers=reader).status_code == 403
        assert client.post(items, json=body, headers=reader).status_code == 403
        assert client.get(collection, headers={"Host": "suspensa.localhost"}).status_code == 404


def publisher(client: TestClient) -> Headers:
    response = client.post(
        "/api/session",
        headers={"Origin": MARE},
        json={"email": "rita@example.test", "password": os.environ["DEMO_PASSWORD"]},
    )
    assert response.status_code == 200
    return {
        "Origin": MARE,
        "X-CSRF-Token": response.json()["csrf"],
        "Idempotency-Key": str(uuid4()),
    }


def fresh(headers: Headers) -> Headers:
    return headers | {"Idempotency-Key": str(uuid4())}


def register(client: TestClient, headers: Headers, body: Document) -> Document:
    response = client.post(items, json=body, headers=headers)
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    saved: Document = response.json()
    assert saved == {
        "host": client.base_url.host,
        "sku": body["sku"],
        "sizes": ["P", "M", "GG"],
        "revision": 1,
        "published": None,
        "draft": body["entry"],
        "held": False,
    }
    return saved


def apply(
    client: TestClient, headers: Headers, state: Document, action: str, entry: object = None
) -> Document:
    revision = state["revision"]
    assert isinstance(revision, int)
    path = items + "/" + str(state["sku"])
    body = {"action": action, "entry": entry, "revision": revision}
    sent = client.post(path, json=body, headers=fresh(headers))
    assert sent.status_code == 200
    result: Document = sent.json()
    assert result["revision"] == revision + 1
    assert result["sizes"] == state["sizes"]
    assert result["sku"] == state["sku"]
    assert client.get(path, headers=headers).json() == result
    return result


def test_invalid_grades_and_identity_injection_cannot_prepare_a_product() -> None:
    with TestClient(app, base_url=AURORA) as client:
        valid = login(client)
        body = model("LISTRA-20")
        denied = valid | {"X-CSRF-Token": "other"}
        assert client.get(items, headers=denied).status_code == 403
        assert client.post(items, json=body, headers=denied).status_code == 403
        foreign = valid | {"Origin": MARE}
        assert client.post(items, json=body, headers=foreign).status_code == 403
        for name in ("Idempotency-Key", "X-CSRF-Token"):
            duplicate = [*valid.items(), (name, valid[name])]
            assert client.post(items, json=body, headers=duplicate).status_code == 403
        for sku in ("RS", "A" * 49, "amarela", "-SKU", "SKU-", "SKU--1", "SKU_1", "SKU 1"):
            invalid = body | {"sku": sku}
            assert client.post(items, json=invalid, headers=valid).status_code == 422
        for sizes in ([], ["P", "P"], ["G", "XG"], ["p"], ["G", "G", "M"]):
            invalid = body | {"sizes": sizes}
            assert client.post(items, json=invalid, headers=valid).status_code == 422
        for override in ({"host": "mare.localhost"}, {"actor": "rita"}, {"published": True}):
            assert client.post(items, json=body | override, headers=valid).status_code == 422
        assert client.post(items, json=model("ORLA-27"), headers=valid).status_code == 409
        missing = items + "/LISTRA-20"
        assert client.get(missing, headers=valid).status_code == 409
        command = {"action": "publish", "revision": 1, "entry": None}
        assert client.post(missing, json=command, headers=valid).status_code == 409
        for path in (items, collection):
            assert client.get(path, headers=valid, params={"after": "a--b"}).status_code == 422


def test_two_editors_racing_for_one_sku_leave_only_one_private_model() -> None:
    with TestClient(app, base_url=AURORA) as first, TestClient(app, base_url=AURORA) as second:
        clients = [first, second]
        sessions = [login(client) for client in clients]
        bodies = [model("RIVAL-03", cents) for cents in (12001, 12002)]
        barrier = Barrier(2, timeout=15)

        def create(index: int) -> int:
            barrier.wait()
            reply = clients[index].post(items, json=bodies[index], headers=sessions[index])
            return reply.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(create, [0, 1]))
        assert sorted(results) == [200, 409]
        winner = results.index(200)
        original = bodies[winner]
        key = sessions[1] | {"Idempotency-Key": sessions[winner]["Idempotency-Key"]}
        replay = register(second, key, original)
        path = items + "/RIVAL-03"
        assert first.get(path, headers=sessions[0]).json() == replay
        assert second.post(items, json=original, headers=fresh(key)).status_code == 409
        changed = original | {"sizes": ["G"]}
        assert second.post(items, json=changed, headers=key).status_code == 409
        assert second.post(items, json=model("OUTRA-03"), headers=key).status_code == 409
        assert second.get(items + "/OUTRA-03", headers=key).status_code == 409
        command = {"action": "publish", "revision": 1, "entry": None}
        assert second.post(path, json=command, headers=key).status_code == 409
        change_grade = command | {"sizes": ["G"]}
        assert second.post(path, json=change_grade, headers=fresh(key)).status_code == 422
        titular = second.get(catalog, headers=key).json()
        save = {"action": "save", "revision": titular["revision"], "entry": original["entry"]}
        assert second.post(catalog, json=save, headers=key).status_code == 409
        assert second.get(catalog, headers=key).json() == titular
        assert "RIVAL-03" not in first.get(collection).text

    # A valid size is still an invalid replacement for the accepted grade.
    schema = database("grade_schema", "MIGRATION_PASSWORD")
    with schema.connect() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(UUID(int=1))})
        with pytest.raises(DBAPIError) as changed_grade:
            db.execute(text("UPDATE demo_offers SET sizes=ARRAY['P'] WHERE sku='RIVAL-03'"))
        error = changed_grade.value.orig
        assert getattr(error, "sqlstate", None) == "23514"
        assert getattr(getattr(error, "diag", None), "constraint_name", None) == "product_identity"


def test_independent_shops_can_sell_the_same_sku_without_changing_the_first_shirt() -> None:
    with TestClient(app, base_url=AURORA) as home, TestClient(app, base_url=MARE) as away:
        a = login(home)
        m = publisher(away) | {"Idempotency-Key": a["Idempotency-Key"]}
        feature = home.get(display).json()
        audience = away.get(display).json()
        sku = "TRAMA-27"
        body = model(sku)
        left = register(home, a, body)
        right = register(away, m, model(sku, 18490))
        assert sku not in home.get(collection).text
        assert sku not in away.get(collection).text
        initial = apply(home, a, left, "publish")
        assert sku not in away.get(collection).text
        apply(away, m, right, "publish")
        # A lost create response must resolve to the original draft, even after publication.
        assert register(home, a, body) == left
        assert home.get(items + "/" + sku, headers=a).json() == initial
        offer = next(row for row in home.get(collection).json()["items"] if row["sku"] == sku)
        # TRAMA may follow the first page of the neighbouring shop.
        other = away.get(collection, params={"after": "TRAMA-26"}).json()["items"]
        assert len(other) == 1
        assert other[0]["sku"] == sku
        assert other[0]["unit_cents"] == 18490
        assert other[0]["id"] != offer["id"]
        assert offer["sizes"] == ["P", "M", "GG"]
        assert offer["unit_cents"] == 17990

        line = {
            "sku": sku,
            "offer_id": offer["id"],
            "revision": offer["revision"],
            "size": "P",
            "quantity": 1,
        }
        order = fresh(a)
        foreign = line | {"offer_id": other[0]["id"]}
        invalid = line | {"size": "G"}
        assert home.post(purchases, json=foreign, headers=order).status_code == 409
        assert home.post(purchases, json=invalid, headers=order).status_code == 422
        response = home.post(purchases, json=line, headers=order)
        assert response.status_code == 200
        receipt = response.json()
        assert receipt["total_cents"] == 17990
        assert receipt["offer_id"] == offer["id"]
        updated = apply(home, a, initial, "save", model(sku, 19990)["entry"])
        assert offer in home.get(collection).json()["items"]
        changed = apply(home, a, updated, "publish")
        assert home.post(purchases, json=line, headers=fresh(a)).status_code == 409
        withdrawn = apply(home, a, changed, "withdraw")
        assert sku not in home.get(collection).text
        assert home.post(purchases, json=line, headers=order).json() == receipt
        final = apply(home, a, withdrawn, "publish")
        assert final["published"] == model(sku, 19990)["entry"]
        assert home.post(purchases, json=line, headers=fresh(a)).status_code == 409
        assert receipt in home.get(purchases, headers=a).json()["purchases"]
        assert home.get(display).json() == feature
        assert away.get(display).json() == audience


def test_private_and_public_cursors_ignore_inserts_before_the_boundary() -> None:
    with TestClient(app, base_url=MARE) as client:
        headers = publisher(client)

        def publish(sku: str) -> None:
            draft = register(client, fresh(headers), model(sku))
            apply(client, headers, draft, "publish")

        skus = [f"GRADE-{index:02}" for index in range(1, 14)]
        for sku in reversed(skus[2:]):
            publish(sku)
        # Same editor, action and revision. Only the target SKU changes.
        first_path, second_path = (items + "/" + code for code in skus[:2])
        second_draft = register(client, fresh(headers), model(skus[1]))
        register(client, fresh(headers), model(skus[0]))
        intent = fresh(headers)
        command = {"action": "publish", "revision": 1, "entry": None}
        assert client.post(first_path, headers=intent, json=command).status_code == 200
        assert client.post(second_path, headers=intent, json=command).status_code == 409
        assert client.get(second_path, headers=headers).json() == second_draft
        apply(client, headers, second_draft, "publish")

        hidden = "GRADE-04A"
        register(client, fresh(headers), model(hidden))
        private_skus = sorted([*skus, hidden])
        cursors: dict[str, str] = {}
        for path, expected in ((items, private_skus), (collection, skus)):
            response = client.get(path, headers=headers)
            assert response.status_code == 200
            assert "no-store" in response.headers["cache-control"]
            first = response.json()
            assert [row["sku"] for row in first["items"]] == expected[:12]
            assert first["next_after"] == expected[11]
            cursors[path] = first["next_after"]
            if path == items:
                assert first["host"] == "mare.localhost"
            else:
                assert hidden not in response.text
                assert "draft" not in response.text

        publish("GRADE-00")
        for path, expected in ((items, private_skus), (collection, skus)):
            second = client.get(path, headers=headers, params={"after": cursors[path]}).json()
            tail = [row["sku"] for row in second["items"]]
            assert [code for code in tail if code.startswith("GRADE-")] == expected[12:]
            assert second["next_after"] is None
