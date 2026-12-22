"""The two browsers share a reviewed cart, never their HTTP operation keys."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event as sql_event
from sqlalchemy import text

from marketplace.bootstrap.api import app, engine
from marketplace.bootstrap.database import database
from marketplace.modules.platform.tests.test_stores_http import AURORA, MARE, login

pytestmark = pytest.mark.integration
type Doc = dict[str, Any]
type Headers = dict[str, str]
orders = "/api/orders"
schema = database("grade_schema", "MIGRATION_PASSWORD")


def write(headers: Headers) -> Headers:
    return headers | {"Idempotency-Key": str(uuid4())}


def fill(client: TestClient, headers: Headers, coupon: bool = False) -> Doc:
    current = client.get("/api/cart", headers=headers).json()
    assert not current["lines"]
    shirts = client.get("/api/shop", params={"q": "ORLA-27"}).json()["items"]
    shirt = next(row for row in shirts if row["sku"] == "ORLA-27")
    for color, label in (("AZ", "ANA 10"), ("BR", "BIA 12")):
        selection = {
            "offer_id": shirt["offer_id"],
            "revision": shirt["revision"],
            "sku": "ORLA-27-" + color,
            "size": "M",
            "quantity": 1,
            "print": label,
        }
        choice = {
            "action": "add",
            "line_id": None,
            "selection": selection,
            "delivery": None,
            "coupon": None,
            "intent": current["intent"],
            "revision": current["revision"],
        }
        response = client.post("/api/cart", headers=write(headers), json=choice)
        assert response.status_code == 200
        current = response.json()
    if coupon:
        terms = {
            "action": "terms",
            "delivery": "pickup",
            "coupon": "TORCIDA10",
            "line_id": None,
            "selection": None,
            "intent": current["intent"],
            "revision": current["revision"],
        }
        current = client.post("/api/cart", headers=write(headers), json=terms).json()
    return {key: current[key] for key in ("intent", "revision", "total_cents")} | {
        "destination": None
    }


def paired(
    left: TestClient, right: TestClient, route: str, headers: list[Headers], bodies: list[Doc]
) -> list[tuple[int, Doc]]:
    barrier = Barrier(2, timeout=10)

    def worker(i: int) -> tuple[int, Doc]:
        client = (left, right)[i]
        barrier.wait()
        response = client.post(route, json=bodies[i], headers=write(headers[i]))
        return response.status_code, response.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(worker, range(2)))


def event(c: TestClient, h: Headers, ref: str, action: str, adjustment: str | None = None) -> Doc:
    payload = {"action": action, "adjustment_id": adjustment}
    headers = write(h)
    path = f"{orders}/{ref}/events"
    response = c.post(path, json=payload, headers=headers)
    assert response.status_code == 200
    again = c.post(path, json=payload, headers=headers)
    assert again.status_code == 200
    assert again.json() == response.json()
    receipt: Doc = response.json()
    payment: Doc = receipt["payment"]
    return payment


def test_b1_shared_intent_d1_concurrent_returns_d4_recovery() -> None:
    with (
        TestClient(app, base_url=AURORA) as a,
        TestClient(app, base_url=AURORA) as b,
        TestClient(app, base_url=MARE) as other,
    ):
        headers = [login(a), login(b)]
        h = headers[0]
        private = login(other, MARE)
        terms = fill(a, h)
        pair = paired(a, b, orders, headers, [terms, terms])
        assert [item[0] for item in pair] == [200, 200]
        order = pair[0][1]
        assert order == pair[1][1]
        ref = order["id"]
        assert [item["print"] for item in order["lines"]] == ["ANA 10", "BIA 12"]
        assert order["payment"]["status"] == "queued"
        lookup = orders + "?intent=" + terms["intent"]
        assert a.get(lookup, headers=h).json()["items"] == [order]
        assert other.get(lookup, headers=private).json()["items"] == []
        assert other.get(orders + "/" + ref, headers=private).status_code == 404
        assert other.get(orders + "?scope=store", headers=private).status_code == 403
        assert a.get(orders).status_code in (401, 422)
        assert not a.get("/api/cart", headers=h).json()["lines"]
        changed = terms | {"total_cents": terms["total_cents"] + 1}
        assert a.post(orders, headers=write(h), json=changed).status_code == 409
        assert event(a, h, ref, "timeout")["status"] == "uncertain"
        assert event(a, h, ref, "reconcile")["status"] == "pending"
        payment = event(a, h, ref, "capture")
        assert payment["captured_cents"] == terms["total_cents"]
        assert payment["status"] == "paid"
        assert payment["seller_cents"] is None
        assert payment["commission_cents"] is None
        personal = a.get(lookup, headers=h).json()["items"][0]
        assert personal["payment"]["commission_cents"] is None
        office = a.get(f"{orders}/{ref}?scope=store", headers=h).json()["payment"]
        assert office["commission_cents"] > 0
        assert office["seller_cents"] + office["commission_cents"] == payment["net_cents"]
        white = order["lines"][1]
        cancel = {
            "reason": "cancel",
            "quantity": 1,
            "line_id": white["id"],
            "amount_cents": white["unit_cents"],
        }
        adjust = f"{orders}/{ref}/adjustments"
        results = paired(a, b, adjust, headers, [cancel, cancel])
        assert sorted(code for code, _ in results) == [202, 409]
        received = a.get(lookup, headers=h).json()["items"][0]
        assert [row["cancelled"] for row in received["lines"]] == [0, 1]
        adjustment = received["payment"]["adjustments"][0]["id"]
        failed = event(a, h, ref, "fail_refund", adjustment)
        assert failed["pending_cents"] == white["unit_cents"]
        assert failed["available_cents"] == white["unit_cents"]
        resumed = event(a, h, ref, "retry", adjustment)
        assert resumed["pending_cents"] == failed["pending_cents"]
        settled = event(a, h, ref, "refund", adjustment)
        assert settled["pending_cents"] == 0
        assert settled["refunded_cents"] == white["unit_cents"]
        rebate = {"reason": "discount", "quantity": 0, "line_id": None, "amount_cents": 3000}
        key = write(h)
        assert a.post(adjust, json=rebate, headers=key).status_code == 202
        receipt = a.post(adjust, json=rebate, headers=key).json()
        assert len(receipt["payment"]["adjustments"]) == 2
        assert a.post(adjust, json=rebate | {"amount_cents": 3001}, headers=key).status_code == 409
        assert (
            event(a, h, ref, "refund", key["Idempotency-Key"])["refunded_cents"]
            == white["unit_cents"] + 3000
        )


def test_t1_expiry_requires_a_new_review_and_late_capture_needs_resolution() -> None:
    with TestClient(app, base_url=AURORA) as c:
        h = login(c)
        original = fill(c, h, coupon=True)
        shop = UUID(int=1)
        with schema.begin() as db:
            db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(shop)})
            db.execute(
                text("SELECT set_config('app.buyer_id',:id,true)"), {"id": str(UUID(int=101))}
            )
            result = db.execute(
                text("""
                UPDATE carts SET valid_until=clock_timestamp()-interval '1 minute'
                WHERE store_id=:shop AND intent=:intent
            """),
                {"shop": shop, "intent": original["intent"]},
            )
            assert result.rowcount == 1
        assert c.post(orders, headers=write(h), json=original).status_code == 409
        assert c.get(orders + "?intent=" + original["intent"], headers=h).json()["items"] == []
        updated = c.get("/api/cart", headers=h).json()
        assert updated["total_cents"] > original["total_cents"]
        terms = {key: updated[key] for key in ("intent", "revision", "total_cents")} | {
            "destination": None
        }
        response = c.post(orders, headers=write(h), json=terms)
        assert response.status_code == 200
        ref = response.json()["id"]
        event(c, h, ref, "issue")
        assert event(c, h, ref, "expire")["status"] == "expired"
        late = event(c, h, ref, "capture")
        assert late["status"] == "resolution"
        assert late["pending_cents"] == terms["total_cents"]
        assert c.get(orders + "/" + ref, headers=h).json()["reservation"] == "released"


@pytest.mark.parametrize("detail", [True, False])
def test_receipt_does_not_mix_a_reservation_with_a_new_capture(detail: bool) -> None:
    with TestClient(app, base_url=AURORA) as reader, TestClient(app, base_url=AURORA) as writer:
        first, second = login(reader), login(writer)
        terms = fill(writer, second)
        order = writer.post(orders, headers=write(second), json=terms).json()
        ref = order["id"]
        event(writer, second, ref, "issue")
        url = orders + ("/" + ref if detail else "?intent=" + terms["intent"])
        snapshot, proceed = Event(), Event()

        def pause(_db: Any, _cursor: Any, statement: str, *_: Any) -> None:
            if "payment_read(" in statement and not snapshot.is_set():
                snapshot.set()
                assert proceed.wait(12)

        sql_event.listen(engine, "before_cursor_execute", pause)
        with ThreadPoolExecutor(max_workers=1) as pool:
            try:
                old = pool.submit(reader.get, url, headers=first)
                assert snapshot.wait(12)
                assert event(writer, second, ref, "capture")["status"] == "paid"
            finally:
                proceed.set()
                try:
                    response = old.result().json()
                finally:
                    sql_event.remove(engine, "before_cursor_execute", pause)
        before = response if detail else response["items"][0]
        assert before["reservation"] == "reserved"
        assert before["payment"]["status"] == "pending"
        after = reader.get(orders + "/" + ref, headers=first).json()
        assert after["reservation"] == "committed"
        assert after["payment"]["status"] == "paid"


def test_store_history_survives_another_tab_refreshing_the_same_session() -> None:
    with TestClient(app, base_url=AURORA) as first, TestClient(app, base_url=AURORA) as other:
        headers = login(first)
        other.cookies.update(first.cookies)
        started, release = Event(), Event()

        def pause(_db: Any, _cursor: Any, statement: str, *_: Any) -> None:
            if "UPDATE sessions s" in statement and not started.is_set():
                started.set()
                assert release.wait(12)

        with ThreadPoolExecutor(max_workers=1) as pool:
            sql_event.listen(engine, "before_cursor_execute", pause)
            try:
                pending = pool.submit(first.get, orders + "?scope=store", headers=headers)
                assert started.wait(12)
                assert other.get("/api/session").status_code == 200
            finally:
                release.set()
                try:
                    response = pending.result()
                finally:
                    sql_event.remove(engine, "before_cursor_execute", pause)
        assert response.status_code == 200
        assert "items" in response.json()
