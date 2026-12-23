"""Scenario 11 runs only in the disposable acceptance database."""

import os
from uuid import UUID

import pytest
from sqlalchemy import text
from test_campaigns_postgres import User, Users
from test_campaigns_postgres import users as users
from test_checkout_limits_postgres import Offers, basket, post, review
from test_checkout_limits_postgres import offers as offers
from test_direct_orders_postgres import Doc, event, orders, paired, write
from test_team_flow_postgres import schema, scope, shop

pytestmark = pytest.mark.integration
price = 10_000


@pytest.fixture(scope="module", autouse=True)
def isolated() -> None:
    if os.getenv("ENVIRONMENT") != "test" or os.getenv("DB_NAME") != "grade_acceptance":
        pytest.fail("Last-stock checkout requires the isolated grade_acceptance database.")


def checkout(buyer: User, body: Doc) -> str:
    order = post(buyer.client, write(buyer.headers), orders, body)
    ref = str(order["id"])
    event(buyer.client, buyer.headers, ref, "issue")
    return ref


def reserve_group(buyer: User, catalog: Offers) -> None:
    offer, sku = catalog[price]
    client, headers = buyer.client, buyer.headers
    cart = client.get("/api/cart", headers=headers).json()
    assert not cart["lines"]
    for quantity in (10, 10, 9):
        choice = {
            "offer_id": offer,
            "sku": sku + "-AZ",
            "revision": 1,
            "size": "M",
            "quantity": quantity,
            "print": None,
        }
        body = {
            "intent": cart["intent"],
            "revision": cart["revision"],
            "action": "add",
            "selection": choice,
            "line_id": None,
            "delivery": None,
            "coupon": None,
        }
        cart = post(client, write(headers), "/api/cart", body)
    ref = checkout(buyer, review(cart))
    assert event(client, headers, ref, "capture")["status"] == "paid"


def free(catalog: Offers) -> int:
    with schema.connect() as db:
        scope(db)
        count: int = db.execute(
            text("SELECT stock_free(:shop,:sku,'M')"),
            {"shop": shop, "sku": catalog[price][1] + "-AZ"},
        ).scalar_one()
    return count


def race(left: User, right: User, catalog: Offers) -> str:
    buyers = [left, right]
    headers = [person.headers for person in buyers]
    terms = [basket(p.client, p.headers, catalog, (price,)) for p in buyers]
    assert terms[0]["intent"] != terms[1]["intent"]
    result = paired(left.client, right.client, orders, headers, terms)
    assert sorted(status for status, _ in result) == [200, 409]
    index = 0 if result[0][0] == 200 else 1
    winner, other = buyers[index], buyers[1 - index]
    assert result[1 - index][1]["code"] == "stock_conflict"
    reference = str(result[index][1]["id"])
    assert result[index][1]["intent"] == terms[index]["intent"]
    assert free(catalog) == 0
    missing = terms[1 - index]["intent"]
    assert (
        other.client.get(orders, headers=other.headers, params={"intent": missing}).json()["items"]
        == []
    )
    assert other.client.get(f"{orders}/{reference}", headers=other.headers).status_code == 404
    event(winner.client, winner.headers, reference, "issue")
    assert event(winner.client, winner.headers, reference, "capture")["status"] == "paid"
    # Leave the losing customer's basket clean for the next acceptance journey.
    cart = other.client.get("/api/cart", headers=other.headers).json()
    assert cart["intent"] == missing
    (line,) = cart["lines"]
    remove = {
        "intent": missing,
        "revision": cart["revision"],
        "action": "remove",
        "line_id": line["id"],
        "selection": None,
        "delivery": None,
        "coupon": None,
    }
    assert not post(other.client, write(other.headers), "/api/cart", remove)["lines"]
    return reference


def test_two_people_compete_for_the_last_m_then_an_older_payment_arrives(
    users: Users, offers: Offers
) -> None:
    earlier, ana, bia, _ = users
    reserve_group(earlier, offers)
    assert free(offers) == 1
    client, headers = earlier.client, earlier.headers
    late = checkout(earlier, basket(client, headers, offers, (price,)))
    assert free(offers) == 0
    assert event(client, headers, late, "expire")["status"] == "expired"
    assert free(offers) == 1

    winner = race(ana, bia, offers)
    overdue = event(client, headers, late, "capture")
    assert overdue["status"] == "resolution"
    assert overdue["captured_cents"] == overdue["pending_cents"] == price
    assert event(client, headers, late, "capture") == overdue
    (claim,) = overdue["adjustments"]
    assert claim["reason"] == "undeliverable"
    settled = event(client, headers, late, "refund", claim["id"])
    assert settled["refunded_cents"] == price
    assert settled["pending_cents"] == settled["net_cents"] == 0
    assert free(offers) == 0
    with schema.connect() as db:
        scope(db)
        rows = db.execute(
            text("""
                SELECT order_id, state, quantity FROM stock_allocations
                WHERE store_id=:shop AND sku=:sku AND size='M'
                    AND order_id IN (:late,:winner)
            """),
            {
                "shop": shop,
                "sku": offers[price][1] + "-AZ",
                "late": UUID(late),
                "winner": UUID(winner),
            },
        )
        assert set(rows) == {(UUID(late), "released", 1), (UUID(winner), "committed", 1)}
