import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from marketplace.bootstrap.api import app, engine
from marketplace.bootstrap.database import database
from marketplace.modules.commerce.application.purchases import BuyerDenied
from marketplace.modules.commerce.infrastructure.postgres import PurchaseRepository
from marketplace.modules.platform.tests.test_stores_http import AURORA, MARE, login

pytestmark = pytest.mark.integration
schema = database("grade_schema", "MIGRATION_PASSWORD")
first, second = UUID(int=1), UUID(int=2)
buyer = UUID(int=101)
purchases = "/api/demo-purchases"
display = "/api/display-offer"


@contextmanager
def shop(store: UUID, actor: UUID = buyer) -> Iterator[Connection]:
    with schema.begin() as db:
        db.execute(
            text(
                "SELECT set_config('app.store_id',:store,true),"
                "set_config('app.buyer_id',:actor,true)"
            ),
            {"store": str(store), "actor": str(actor)},
        )
        yield db


def selection(client: TestClient, size: str = "M", quantity: int = 2) -> dict[str, object]:
    public = client.get(display)
    assert public.status_code == 200
    assert "no-store" in public.headers["cache-control"]
    offer = public.json()["offer"]
    assert offer["sku"] == "ORLA-27"
    assert offer["sizes"] == ["P", "M", "G", "GG"]
    return {
        "offer_id": offer["id"],
        "sku": offer["sku"],
        "revision": offer["revision"],
        "size": size,
        "quantity": quantity,
    }


def test_private_history_and_price_cannot_be_supplied_by_a_caller() -> None:
    with TestClient(app, base_url=AURORA) as client:
        body = selection(client)
        headers = {"Origin": AURORA, "X-CSRF-Token": "bad", "Idempotency-Key": str(uuid4())}
        assert client.post(purchases, json=body, headers=headers).status_code == 401
        assert client.get(purchases, headers=headers).status_code == 401
        valid = login(client)
        assert client.post(purchases, json=body, headers=headers).status_code == 403
        assert client.get(purchases, headers=headers).status_code == 403
        cross_origin = valid | {"Origin": MARE}
        assert client.post(purchases, json=body, headers=cross_origin).status_code == 403
        invalid: list[dict[str, object]] = [
            {"unit_cents": 1},
            {"total_cents": 0},
            {"store_id": str(second)},
            {"actor": str(buyer)},
            {"quantity": True},
            {"quantity": "1"},
            {"quantity": 11},
            {"size": "invalid"},
        ]
        for extra in invalid:
            assert client.post(purchases, json=body | extra, headers=valid).status_code == 422
        for key in ("Idempotency-Key", "X-CSRF-Token"):
            duplicate = [*valid.items(), (key, valid[key])]
            assert client.post(purchases, json=body, headers=duplicate).status_code == 403
        assert client.get(display, headers={"Host": "suspensa.localhost"}).status_code == 404
        assert client.get(display, headers={"Host": "central.localhost"}).status_code == 404


def test_parallel_retry_survives_loss_and_an_identical_key_in_another_store() -> None:
    # Different sessions prevent the session lock from serializing both clients.
    barrier = Barrier(2)
    key = str(uuid4())
    with (
        TestClient(app, base_url=AURORA) as one,
        TestClient(app, base_url=AURORA) as two,
        TestClient(app, base_url=MARE) as neighbor,
    ):
        a = login(one) | {"Idempotency-Key": key}
        b = login(two) | {"Idempotency-Key": key}
        m = login(neighbor, MARE) | {"Idempotency-Key": key}
        item = selection(one)
        other = selection(neighbor, "G", 1)
        assert item["offer_id"] != other["offer_id"]
        assert neighbor.post(purchases, json=item, headers=m).status_code == 409

        def place(client: TestClient, headers: dict[str, str]) -> dict[str, object]:
            barrier.wait(timeout=15)
            response = client.post(purchases, json=item, headers=headers)
            assert response.status_code == 200
            assert "no-store" in response.headers["cache-control"]
            receipt: dict[str, object] = response.json()
            return receipt

        with ThreadPoolExecutor(max_workers=2) as pool:
            left, right = pool.map(place, [one, two], [a, b])
        assert left == right
        assert left["total_cents"] == 29980
        assert left["operation"] == key
        assert one.post(purchases, json=item | {"size": "G"}, headers=a).status_code == 409
        order = neighbor.post(purchases, json=other, headers=m)
        assert order.status_code == 200
        assert order.json()["id"] != left["id"]
        assert order.json()["total_cents"] == 15990
        for client, headers, expected in ((one, a, left), (neighbor, m, order.json())):
            records = client.get(purchases, headers=headers).json()["purchases"]
            assert [row for row in records if row["operation"] == key] == [expected]

        # Unpublishing the offer cannot erase a committed purchase or change its price.
        with shop(first) as db:
            db.execute(
                text("UPDATE demo_offers SET active=false,unit_cents=19990 WHERE sku='ORLA-27'")
            )
        try:
            assert one.get(display).json() == {"offer": None, "purchases_enabled": True}
            assert left in one.get(purchases, headers=a).json()["purchases"]
            assert one.post(purchases, json=item, headers=a).json() == left
            fresh = a | {"Idempotency-Key": str(uuid4())}
            assert one.post(purchases, json=item, headers=fresh).status_code == 409
        finally:
            with shop(first) as db:
                db.execute(
                    text("UPDATE demo_offers SET active=true,unit_cents=14990 WHERE sku='ORLA-27'")
                )
        assert selection(one)["revision"] != item["revision"]
        assert one.post(purchases, json=item, headers=fresh).status_code == 409

        with shop(first) as db:
            db.execute(text("UPDATE demo_buyers SET active=false"))
        try:
            assert one.get(purchases, headers=a).status_code == 401
            assert one.post(purchases, json=item, headers=a).status_code == 401
            restricted = login(one)
            assert one.get(purchases, headers=restricted).status_code == 403
            assert neighbor.get(purchases, headers=m).status_code == 200
        finally:
            with shop(first) as db:
                db.execute(text("UPDATE demo_buyers SET active=true"))
        assert one.get(purchases, headers=restricted).status_code == 401
        a = login(one)
        assert left in one.get(purchases, headers=a).json()["purchases"]
        with shop(first) as db:
            assert (
                db.scalar(
                    text("SELECT count(*) FROM demo_purchases WHERE operation=:key"), {"key": key}
                )
                == 1
            )
        with shop(first, uuid4()) as db:
            assert db.scalar(text("SELECT count(*) FROM demo_purchases")) == 0
        with shop(first) as db:
            db.execute(
                text(
                    "UPDATE store_hosts SET active=false,suspension_reason='commercial' "
                    "WHERE store_id=:id"
                ),
                {"id": first},
            )
        try:
            assert one.get(display).status_code == 404
            assert one.get(purchases, headers=a).status_code == 404
            assert one.post(purchases, json=item, headers=a).status_code == 404
            assert neighbor.get(display).status_code == 200
        finally:
            with shop(first) as db:
                db.execute(
                    text(
                        "UPDATE store_hosts SET active=true,suspension_reason=NULL "
                        "WHERE store_id=:id"
                    ),
                    {"id": first},
                )
        assert one.get(purchases, headers=a).status_code == 401
        assert one.get(purchases, headers=login(one)).json()["purchases"][0] == left


def test_another_signed_in_person_cannot_read_the_buyers_history() -> None:
    with TestClient(app, base_url=MARE) as owner:
        original = login(owner, MARE)
        body = selection(owner, "P", 3)
        order_ids = []
        for _ in range(11):
            response = owner.post(
                purchases, json=body, headers=original | {"Idempotency-Key": str(uuid4())}
            )
            assert response.status_code == 200
            order_ids.append(response.json()["id"])
        records = owner.get(purchases, headers=original).json()["purchases"]
        assert [item["id"] for item in records] == order_ids[-10:][::-1]
    actor = uuid4()
    with shop(second) as db:
        db.execute(
            text("""
            INSERT INTO members(store_id,actor,email,password_hash,can_edit)
            SELECT store_id,:actor,'outra@example.test',password_hash,false FROM members
            WHERE actor=:buyer
        """),
            {"actor": actor, "buyer": buyer},
        )
    try:
        with TestClient(app, base_url=MARE) as client:
            response = client.post(
                "/api/session",
                headers={"Origin": MARE},
                json={
                    "email": "outra@example.test",
                    "password": os.environ["DEMO_PASSWORD"],
                },
            )
            assert response.status_code == 200
            headers = {
                "Origin": MARE,
                "X-CSRF-Token": response.json()["csrf"],
                "Idempotency-Key": str(uuid4()),
            }
            assert client.get(purchases, headers=headers).status_code == 403
            assert (
                client.post(purchases, json=selection(client), headers=headers).status_code == 403
            )
            with shop(second) as db:
                db.execute(
                    text("INSERT INTO demo_buyers VALUES (:store,:actor,true)"),
                    {"store": second, "actor": actor},
                )
            assert client.get(purchases, headers=headers).status_code == 401
            response = client.post(
                "/api/session",
                headers={"Origin": MARE},
                json={"email": "outra@example.test", "password": os.environ["DEMO_PASSWORD"]},
            )
            assert response.status_code == 200
            headers["X-CSRF-Token"] = response.json()["csrf"]
            assert client.get(purchases, headers=headers).json() == {"purchases": []}
    finally:
        with shop(second) as db:
            for table in ("sessions", "demo_buyers", "members"):
                db.execute(text(f"DELETE FROM {table} WHERE actor=:actor"), {"actor": actor})


def test_database_requires_real_session_even_when_actor_and_host_are_known() -> None:
    with engine.connect() as db:
        for table in ("demo_offers", "demo_buyers", "demo_purchases"):
            assert not db.scalar(
                text(
                    "SELECT has_table_privilege(current_user,:table,'SELECT,INSERT,UPDATE,DELETE')"
                ),
                {"table": table},
            )
        assert not db.scalar(
            text("SELECT has_function_privilege('grade_worker','demo_offer(uuid)','EXECUTE')")
        )
        assert (
            db.scalar(text("SELECT nullif(current_setting('app.purchase_session',true),'')"))
            is None
        )
        assert db.scalar(text("SELECT nullif(current_setting('app.buyer_id',true),'')")) is None
    with engine.connect() as db:
        db.execute(
            text(
                "SELECT set_config('app.store_id',:store,true),"
                "set_config('app.buyer_id',:buyer,true)"
            ),
            {"store": str(first), "buyer": str(buyer)},
        )
        repository = PurchaseRepository(db, first)
        assert not repository.authorize(buyer)
        with pytest.raises(BuyerDenied):
            repository.history(buyer)
