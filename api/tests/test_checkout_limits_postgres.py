"""Exact amounts for the adversarial examples in B1, B2, D1, D4 and T1."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from marketplace.bootstrap.api import app
from marketplace.bootstrap.database import database
from marketplace.modules.commerce.domain import cart
from marketplace.modules.commerce.infrastructure.carts import CartRepository
from marketplace.modules.commerce.infrastructure.orders import OrderRepository
from marketplace.modules.platform.tests.test_stores_http import AURORA, login

pytestmark = pytest.mark.integration
type Document = dict[str, Any]
type Headers = dict[str, str]
type Offers = dict[int, tuple[str, str]]
orders = "/api/orders"
shop = UUID(int=1)


@pytest.fixture
def offers() -> Iterator[Offers]:
    """Private SKUs keep the original collections and their revisions untouched."""
    schema = database("grade_schema", "MIGRATION_PASSWORD")
    fixtures: Offers = {}
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(shop)})
        for cents in (3000, 7000, 10_000):
            code = "LIMITE-" + uuid4().hex.upper()
            reference = uuid4()
            db.execute(
                text("""
                    INSERT INTO demo_offers(store_id,id,sku,name,unit_cents)
                    VALUES (:shop,:id,:sku,'Camisa de ensaio',:amount)
                """),
                {"shop": shop, "id": reference, "sku": code, "amount": cents},
            )
            fixtures[cents] = (str(reference), code)
    try:
        yield fixtures
    finally:
        with schema.begin() as db:
            db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(shop)})
            for reference_id, sku in fixtures.values():
                result = db.execute(
                    text("DELETE FROM demo_offers WHERE store_id=:shop AND id=:id AND sku=:sku"),
                    {"shop": shop, "id": UUID(reference_id), "sku": sku},
                )
                assert result.rowcount == 1
        schema.dispose()


def write(headers: Headers) -> Headers:
    return headers | {"Idempotency-Key": str(uuid4())}


def post(
    client: TestClient,
    headers: Headers,
    url: str,
    body: Document,
    expected: int = 200,
) -> Document:
    response = client.post(url, headers=headers, json=body)
    assert response.status_code == expected
    document: Document = response.json()
    return document


def event(
    client: TestClient, headers: Headers, order: str, action: str, claim: str | None = None
) -> Document:
    endpoint = f"{orders}/{order}/events"
    payload = {"action": action, "adjustment_id": claim}
    key = write(headers)
    response = post(client, key, endpoint, payload)
    assert post(client, key, endpoint, payload) == response
    payment: Document = response["payment"]
    return payment


def review(state: Document) -> Document:
    return {k: state[k] for k in ("intent", "revision", "total_cents")} | {"destination": None}


def basket(
    client: TestClient,
    headers: Headers,
    options: Offers,
    prices: tuple[int, ...],
    coupon: bool = False,
) -> Document:
    route = "/api/cart"
    current = client.get(route, headers=headers).json()
    assert not current["lines"]
    for index, amount in enumerate(prices):
        offer_id, code = options[amount]
        choice = {
            "offer_id": offer_id,
            "revision": 1,
            "sku": code + ("-AZ" if index == 0 else "-BR"),
            "size": "M",
            "quantity": 1,
            "print": None,
        }
        body = {
            "action": "add",
            "intent": current["intent"],
            "revision": current["revision"],
            "selection": choice,
            "line_id": None,
            "delivery": None,
            "coupon": None,
        }
        current = post(client, write(headers), route, body)
    if coupon:
        terms = {
            "action": "terms",
            "intent": current["intent"],
            "revision": current["revision"],
            "selection": None,
            "line_id": None,
            "delivery": "pickup",
            "coupon": "TORCIDA10",
        }
        current = post(client, write(headers), route, terms)
    assert current["subtotal_cents"] == sum(prices)
    return review(current)


def paid(
    client: TestClient, headers: Headers, options: Offers, prices: tuple[int, ...]
) -> Document:
    accepted = basket(client, headers, options, prices)
    order = post(client, write(headers), orders, accepted)
    event(client, headers, order["id"], "issue")
    receipt = event(client, headers, order["id"], "capture")
    assert receipt["captured_cents"] == sum(prices)
    return order


def adjustment(amount: int, line: str | None = None) -> Document:
    return {
        "reason": "cancel" if line else "discount",
        "line_id": line,
        "quantity": 1 if line else 0,
        "amount_cents": amount,
    }


def test_b1_distinguish_two_http_requests_from_two_real_receipts(offers: Offers) -> None:
    with TestClient(app, base_url=AURORA) as a, TestClient(app, base_url=AURORA) as b:
        clients, headers = [a, b], [login(a), login(b)]
        terms = basket(a, headers[0], offers, (10_000,))
        barrier = Barrier(2, timeout=10)

        def order(i: int) -> Document:
            outgoing = write(headers[i])
            barrier.wait()
            return post(clients[i], outgoing, orders, terms)

        with ThreadPoolExecutor(2) as pool:
            first, second = pool.map(order, range(2))
        assert first == second
        ref = first["id"]
        assert first["payment"]["total_cents"] == 10_000
        event(a, headers[0], ref, "issue")
        single = event(a, headers[0], ref, "capture")
        assert single["captured_cents"] == 10_000
        assert event(b, headers[1], ref, "capture") == single

        schema = database("grade_schema", "MIGRATION_PASSWORD")
        with schema.begin() as db:
            db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(shop)})
            row = db.execute(
                text("""
                SELECT count(*) AS tasks, count(DISTINCT t.id) AS attempts
                FROM payment_attempts t JOIN payment_outbox b
                    ON (b.store_id,b.order_id,b.attempt_id)=(t.store_id,t.order_id,t.id)
                WHERE t.store_id=:shop AND t.order_id=:ord
            """),
                {"shop": shop, "ord": UUID(ref)},
            ).one()
            assert row.tasks == row.attempts == 1
        schema.dispose()
        extra = event(a, headers[0], ref, "excess")
        assert extra["captured_cents"] == 20_000
        assert extra["excess_cents"] == extra["pending_cents"] == 10_000
        assert extra["status"] == "resolution"
        assert event(b, headers[1], ref, "excess") == extra
        history = a.get(orders + "?intent=" + terms["intent"], headers=headers[0]).json()["items"]
        assert len(history) == 1
        assert len(history[0]["lines"]) == 1
        assert history[0]["reservation"] == "committed"


@pytest.mark.parametrize("accepted_first", [False, True])
def test_t1_never_charge_100_after_a_review_for_90(
    offers: Offers, monkeypatch: pytest.MonkeyPatch, accepted_first: bool
) -> None:
    with TestClient(app, base_url=AURORA) as client:
        h = login(client)
        # The coupon expires before the reservation. The sale can still be paid.
        monkeypatch.setattr(cart, "LIFETIME", timedelta(minutes=1))
        old = basket(client, h, offers, (10_000,), coupon=True)
        assert old["total_cents"] == 9000
        lookup = orders + "?intent=" + old["intent"]
        submit = write(h)
        if accepted_first:
            post(client, submit, orders, old)  # The tab lost the response.
        # Move both application clocks forward. Never rewrite a completed order.
        cart_now = CartRepository.now
        order_now = OrderRepository.now

        def cart_clock(repo: CartRepository) -> datetime:
            return cart_now(repo) + timedelta(minutes=2)

        def checkout_clock(repo: OrderRepository) -> datetime:
            return order_now(repo) + timedelta(minutes=2)

        with monkeypatch.context() as clock:
            clock.setattr(CartRepository, "now", cart_clock)
            clock.setattr(OrderRepository, "now", checkout_clock)
            if accepted_first:
                recovered = client.get(lookup, headers=h).json()["items"]
                assert len(recovered) == 1
                result = post(client, submit, orders, old)
                assert result == recovered[0] == post(client, write(h), orders, old)
                assert result["payment"]["total_cents"] == 9000
                assert result["discount_cents"] == 1000
            else:
                post(client, submit, orders, old, 409)
                assert not client.get(lookup, headers=h).json()["items"]
                corrected = review(client.get("/api/cart", headers=h).json())
                assert corrected["intent"] != old["intent"]
                assert corrected["total_cents"] == 10_000
                result = post(client, write(h), orders, corrected)
            event(client, h, result["id"], "issue")
            charged = event(client, h, result["id"], "capture")
            assert charged["captured_cents"] == (9000 if accepted_first else 10_000)


@pytest.mark.parametrize(("index", "counts"), [(0, [1, 0]), (1, [0, 1]), (None, [0, 0])])
def test_b2_a_return_of_100_can_have_three_different_effects(
    offers: Offers, index: int | None, counts: list[int]
) -> None:
    with TestClient(app, base_url=AURORA) as client:
        h = login(client)
        order = paid(client, h, offers, (10_000, 10_000))
        path = f"{orders}/{order['id']}"
        line = None if index is None else order["lines"][index]["id"]
        key = write(h)
        proposal = adjustment(10_000, line)
        first = post(client, key, path + "/adjustments", proposal, 202)
        assert post(client, key, path + "/adjustments", proposal, 202) == first
        receipt = event(client, h, order["id"], "refund", key["Idempotency-Key"])
        assert receipt["net_cents"] == 10_000
        confirmed = client.get(path, headers=h).json()
        assert [item["cancelled"] for item in confirmed["lines"]] == counts
        assert len(confirmed["payment"]["adjustments"]) == 1


@pytest.mark.parametrize(
    ("pair", "codes"), [((1, 1), [202, 409]), ((0, 1), [202, 202]), ((1, 0), [202, 202])]
)
def test_d1_two_operators_read_both_lines_before_the_first_cancellation(
    offers: Offers, pair: tuple[int, int], codes: list[int]
) -> None:
    with TestClient(app, base_url=AURORA) as a, TestClient(app, base_url=AURORA) as b:
        clients, headers = [a, b], [login(a), login(b)]
        order = paid(a, headers[0], offers, (10_000, 10_000))
        path = f"{orders}/{order['id']}"
        barrier = Barrier(2, timeout=10)

        def compete(i: int) -> int:
            observed = clients[i].get(path, headers=headers[i]).json()
            assert [item["cancelled"] for item in observed["lines"]] == [0, 0]
            wanted = adjustment(10_000, observed["lines"][pair[i]]["id"])
            barrier.wait()
            response = clients[i].post(
                path + "/adjustments", headers=write(headers[i]), json=wanted
            )
            return response.status_code

        with ThreadPoolExecutor(2) as pool:
            assert sorted(pool.map(compete, range(2))) == codes
        final = a.get(path, headers=headers[0]).json()
        expected = [0, 1] if pair == (1, 1) else [1, 1]
        assert [item["cancelled"] for item in final["lines"]] == expected
        assert final["payment"]["pending_cents"] == 10_000 * sum(expected)


def test_d1_and_d4_70_stay_committed_when_the_provider_declines_the_refund(
    offers: Offers,
) -> None:
    with TestClient(app, base_url=AURORA) as client:
        h = login(client)
        order = paid(client, h, offers, (7000, 3000))
        ref = order["id"]
        path = f"{orders}/{ref}/adjustments"
        claim = write(h)
        post(client, claim, path, adjustment(7000, order["lines"][0]["id"]), 202)
        failed = event(client, h, ref, "fail_refund", claim["Idempotency-Key"])
        assert failed["pending_cents"] == 7000
        assert failed["available_cents"] == 3000
        assert failed["adjustments"][0]["status"] == "failed"
        post(client, write(h), path, adjustment(4000), 409)
        rebate = write(h)
        post(client, rebate, path, adjustment(3000), 202)
        resumed = event(client, h, ref, "retry", claim["Idempotency-Key"])
        assert resumed["pending_cents"] == 10_000
        assert resumed["available_cents"] == 0
        refunded = event(client, h, ref, "refund", claim["Idempotency-Key"])
        assert refunded["pending_cents"] == 3000
        assert refunded["refunded_cents"] == 7000
        assert refunded["available_cents"] == 0
        complete = event(client, h, ref, "refund", rebate["Idempotency-Key"])
        assert (
            complete["net_cents"] == complete["pending_cents"] == complete["available_cents"] == 0
        )
        receipt = client.get(f"{orders}/{ref}", headers=h).json()
        assert [item["cancelled"] for item in receipt["lines"]] == [1, 0]
