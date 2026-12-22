"""Two independent sessions must see the same current intent, never another store's."""

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Barrier
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from marketplace.bootstrap.api import app, engine
from marketplace.bootstrap.database import database
from marketplace.modules.platform.tests.test_stores_http import AURORA, MARE

pytestmark = pytest.mark.integration
schema = database("grade_schema", "MIGRATION_PASSWORD")
first = UUID(int=1)
second = UUID(int=2)
buyer = UUID(int=455)
type Document = dict[str, Any]
type Headers = dict[str, str]


@contextmanager
def scope(store: UUID) -> Iterator[Connection]:
    with schema.begin() as db:
        db.execute(
            text("""
                SELECT set_config('app.store_id',:store,true),
                    set_config('app.buyer_id',:actor,true)
            """),
            {"store": str(store), "actor": str(buyer)},
        )
        yield db


@pytest.fixture
def customer() -> Iterator[str]:
    email = "cart@example.test"
    try:
        for store in (first, second):
            with scope(store) as db:
                db.execute(
                    text("""
                        INSERT INTO members(store_id,actor,email,password_hash,can_edit)
                        SELECT store_id,:actor,:email,password_hash,false FROM members
                        WHERE actor=:lia
                    """),
                    {"actor": buyer, "email": email, "lia": UUID(int=101)},
                )
                db.execute(
                    text("INSERT INTO demo_buyers(store_id,actor) VALUES(:store,:buyer)"),
                    {"store": store, "buyer": buyer},
                )
        yield email
    finally:
        for store in (first, second):
            with scope(store) as db:
                for table in ("cart_changes", "carts", "sessions", "demo_buyers", "members"):
                    db.execute(text(f"DELETE FROM {table} WHERE actor=:actor"), {"actor": buyer})


def sign_in(client: TestClient, origin: str, email: str) -> Headers:
    reply = client.post(
        "/api/session",
        headers={"Origin": origin},
        json={"email": email, "password": os.environ["DEMO_PASSWORD"]},
    )
    assert reply.status_code == 200
    return {"Origin": origin, "X-CSRF-Token": reply.json()["csrf"]}


def read(client: TestClient, headers: Headers) -> Document:
    response = client.get("/api/cart", headers=headers)
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    state: Document = response.json()
    return state


def choice(client: TestClient) -> Document:
    response = client.get("/api/shop", params={"q": "orla-27", "size": "M", "color": "blue"})
    assert response.status_code == 200
    page = response.json()
    offer = next(item for item in page["items"] if item["sku"] == "ORLA-27")
    blue = next(row for row in offer["variants"] if row["color"] == "blue")
    assert blue["sku"] == "ORLA-27-AZ"
    assert "M" in blue["sizes"]
    return {
        "offer_id": offer["offer_id"],
        "sku": blue["sku"],
        "revision": offer["revision"],
        "quantity": 1,
        "print": "ANA 10",
        "size": "M",
    }


def command(state: Document, action: str, **kwargs: object) -> Document:
    return {
        "intent": state["intent"],
        "revision": state["revision"],
        "action": action,
        "line_id": None,
        "selection": None,
        "delivery": None,
        "coupon": None,
    } | kwargs


def submit(client: TestClient, headers: Headers, data: Document, expected: int = 200) -> Document:
    response = client.post(
        "/api/cart", headers={"Idempotency-Key": str(uuid4())} | headers, json=data
    )
    assert response.status_code == expected
    reply: Document = response.json()
    return reply


def test_public_filters_are_literal_and_private_cart_needs_a_real_session() -> None:
    with TestClient(app, base_url=AURORA) as client:
        page = client.get("/api/shop").json()
        assert page["host"] == "aurora.localhost"
        assert page["distinct_prints"]
        assert [size["size"] for size in page["guide"]] == ["P", "M", "G", "GG"]
        assert client.get("/api/shop", params={"q": "%_"}).json()["items"] == []
        assert client.get("/api/shop", params={"after": "Z" * 49}).status_code == 422
        assert client.get("/api/shop", params={"color": "red"}).status_code == 422
        assert client.get("/api/shop", headers={"Host": "suspensa.localhost"}).status_code == 404
        headers = {"X-CSRF-Token": "not-a-session"}
        assert client.get("/api/cart", headers=headers).status_code == 401

    with engine.connect() as db:
        for table in ("carts", "cart_changes"):
            assert not db.scalar(
                text("SELECT has_table_privilege(current_user,:t,'SELECT,UPDATE,INSERT,DELETE')"),
                {"t": table},
            )
        db.execute(
            text("""
                SELECT set_config('app.store_id',:store,true),
                    set_config('app.buyer_id',:actor,true)
            """),
            {"store": str(first), "actor": str(UUID(int=101))},
        )
        with pytest.raises(DBAPIError):
            db.execute(
                text("SELECT cart_lock(:shop,:actor,:intent)"),
                {"shop": first, "actor": UUID(int=101), "intent": uuid4()},
            )


def test_d6_prints_survive_two_tabs_and_store_boundaries(customer: str) -> None:
    with TestClient(app, base_url=AURORA) as home, TestClient(app, base_url=MARE) as away:
        local = sign_in(home, AURORA, customer)
        visiting = sign_in(away, MARE, customer)
        start = read(home, local)
        other = read(away, visiting)
        assert start["intent"] != other["intent"]
        data = choice(home)
        command_a = command(start, "add", selection=data)
        submit(home, local | {"Origin": MARE}, command_a, 403)
        submit(home, local | {"X-CSRF-Token": "wrong"}, command_a, 403)
        submit(home, local, command_a | {"store_id": str(second)}, 422)
        submit(away, visiting, command(other, "add", selection=data), 409)
        assert read(away, visiting) == other
        one = submit(home, local, command_a)
        pair = submit(home, local, command(one, "add", selection=data | {"print": "BIA 11"}))
        line = pair["lines"][1]["id"]
        body = command(pair, "edit", line_id=line, selection=data | {"print": "BIA 12"})
        edited = submit(home, local, body)
        assert read(home, local) == edited
        assert edited["lines"][0] == one["lines"][0]
        assert edited["lines"][1]["id"] == line
        assert edited["lines"][1]["print"] == "BIA 12"
        removed = submit(home, local, command(edited, "remove", line_id=line))
        assert removed["lines"] == one["lines"]
        assert not away.get("/api/shop").json()["distinct_prints"]
        selection = choice(away)
        single = submit(away, visiting, command(other, "add", selection=selection))
        conflict = command(single, "add", selection=selection | {"print": "BIA 11"})
        submit(away, visiting, conflict, 409)
        assert read(away, visiting) == single


def test_same_operation_converges_and_expiry_invalidates_the_previous_review(customer: str) -> None:
    with TestClient(app, base_url=AURORA) as left, TestClient(app, base_url=AURORA) as right:
        clients = (left, right)
        operation = {"Idempotency-Key": str(uuid4())}
        headers = [sign_in(client, AURORA, customer) | operation for client in clients]
        original = read(left, headers[0])
        assert read(right, headers[1]) == original
        add = command(original, "add", selection=choice(left))
        barrier = Barrier(2)

        def repeat(index: int) -> Document:
            barrier.wait(timeout=10)
            return submit(clients[index], headers[index], add)

        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.map(repeat, range(2))
        assert a == b
        assert len(a["lines"]) == 1
        submit(left, headers[0], add | {"selection": choice(left) | {"quantity": 2}}, 409)
        fresh = headers[0] | {"Idempotency-Key": str(uuid4())}
        submit(left, fresh, add, 409)
        terms = command(a, "terms", delivery="shipping", coupon="TORCIDA10")
        quote = submit(left, fresh, terms)
        assert quote["shipping_cents"] == 1500
        assert quote["discount_cents"] > 0
        with scope(first) as db:
            db.execute(text("UPDATE carts SET valid_until=clock_timestamp()-interval '1 second'"))
        expired = read(right, headers[1])
        assert expired["intent"] != quote["intent"]
        assert expired["coupon"] is None
        assert expired["total_cents"] == quote["total_cents"] + quote["discount_cents"]
        assert submit(left, headers[0], add) == a
        assert read(left, headers[0]) == expired
        with scope(first) as db:
            db.execute(text("UPDATE demo_buyers SET active=false WHERE actor=:id"), {"id": buyer})
        submit(left, headers[0], add, 401)
