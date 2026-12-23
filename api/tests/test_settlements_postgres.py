"""A real local transaction for delivery, seller transfer, dispute and reversal."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event as sql_event
from sqlalchemy import text
from test_direct_orders_postgres import Doc, Headers, event, fill, orders, paired, write
from test_team_sales_postgres import Drive, editor, runtime, schema, scope, shop
from test_team_sales_postgres import drive as drive

from marketplace.bootstrap.api import app, engine
from marketplace.modules.platform.tests.test_stores_http import AURORA, MARE, login

pytestmark = pytest.mark.integration
base = "/api/settlements"


def balance(client: TestClient, headers: Headers, order: str, day: str = "") -> Doc:
    response = client.get(base, params={"day": day} if day else {}, headers=headers)
    assert response.status_code == 200
    result = response.json()
    assert result["currency"] == "BRL"
    item: Doc = next(row for row in result["rows"] if row["order_id"] == order)
    return item


def deliver(client: TestClient, headers: Headers, order: str) -> None:
    path = f"/api/fulfillment/order/{order}"
    view = client.get(path, headers=headers).json()
    pieces = [piece["id"] for piece in view["pieces"]]
    for body in ({"action": "check"}, {"action": "pickup", "proof": "REC-" + uuid4().hex.upper()}):
        response = client.post(
            path,
            headers=write(headers),
            json=body | {"revision": view["revision"], "pieces": pieces},
        )
        assert response.status_code == 200
        view = response.json()


def request(row: Doc, action: str) -> Doc:
    message: Doc = next(item for item in row["actions"] if item["action"] == action)
    return message


def test_direct_payout_race_and_refund_after_transfer() -> None:
    with TestClient(app, base_url=AURORA) as a, TestClient(app, base_url=AURORA) as b:
        h, other = login(a), login(b)
        created = a.post(orders, json=fill(a, h), headers=write(h))
        assert created.status_code == 200
        order = created.json()["id"]
        for verb in ("issue", "capture"):
            event(a, h, order, verb)
        path = f"{base}/{order}/events"
        waiting = balance(a, h, order)
        assert waiting["source"] == "direct"
        assert waiting["held_cents"] > 0
        assert not waiting["confirm_cents"]
        fake = {
            "action": "confirm",
            "amount_cents": waiting["seller_cents"],
            "revision": waiting["revision"],
        }
        assert a.post(path, json=fake, headers=write(h)).status_code == 409
        deliver(a, h, order)
        ready = balance(a, h, order)
        commit = request(ready, "confirm")
        assert commit["amount_cents"] == ready["seller_cents"]
        assert (
            a.post(
                path, json=commit | {"amount_cents": commit["amount_cents"] - 1}, headers=write(h)
            ).status_code
            == 409
        )
        decisions = paired(a, b, path, [h, other], [commit, commit])
        assert sorted(code for code, _ in decisions) == [200, 409]
        sent = balance(a, h, order)
        assert sent["transferred_cents"] == ready["seller_cents"]
        assert not sent["confirm_cents"]
        assert not sent["reverse_cents"]
        discount = {"reason": "discount", "quantity": 0, "line_id": None, "amount_cents": 3000}
        key = write(h)
        assert (
            a.post(f"{orders}/{order}/adjustments", json=discount, headers=key).status_code == 202
        )
        held = balance(a, h, order)
        assert held["pending_cents"] == 3000
        assert not held["reverse_cents"]
        event(a, h, order, "refund", key["Idempotency-Key"])
        changed = balance(a, h, order)
        reverse = request(changed, "reverse")
        assert reverse["amount_cents"] == 2850
        key = write(h)
        first = a.post(path, json=reverse, headers=key)
        assert first.status_code == 200
        assert a.post(path, json=reverse, headers=key).json() == first.json() | {"replay": True}
        assert a.post(path, json=commit, headers=key).status_code == 409
        assert a.post(path, json=reverse, headers=write(h)).status_code == 409
        final = balance(a, h, order)
        assert final["transferred_cents"] == final["seller_cents"] == sent["seller_cents"] - 2850
        assert final["commission_cents"] == sent["commission_cents"] - 150
        assert [row["kind"] for row in final["movements"]].count("reverse") == 1
        with schema.begin() as db:
            scope(db, shop)
            db.execute(
                text(
                    "UPDATE settlement_operators SET active=false "
                    "WHERE store_id=:shop AND actor=:actor"
                ),
                {"shop": shop, "actor": editor},
            )
        try:
            assert a.get(base, headers=h).status_code == 403
            assert a.post(path, json=reverse, headers=key).status_code == 403
        finally:
            with schema.begin() as db:
                scope(db, shop)
                db.execute(
                    text(
                        "UPDATE settlement_operators SET active=true "
                        "WHERE store_id=:shop AND actor=:actor"
                    ),
                    {"shop": shop, "actor": editor},
                )


def test_team_dispute_is_one_movement_and_stays_visible_across_daily_reports(drive: Drive) -> None:
    order = str(drive.paid().payment.order_id)
    with TestClient(app, base_url=AURORA) as c:
        h = login(c)
        row = balance(c, h, order)
        assert row["source"] == "team"
        path = f"{base}/{order}/events"
        key = write(h)
        dispute = request(row, "dispute")
        answer = c.post(path, headers=key, json=dispute)
        assert answer.status_code == 200
        assert c.post(path, headers=key, json=dispute).json() == answer.json() | {"replay": True}
        assert c.post(path, headers=write(h), json=dispute).status_code == 409
        yesterday = (datetime.now(UTC).date() - timedelta(days=1)).isoformat()
        frozen = balance(c, h, order, yesterday)
        assert frozen["disputed_cents"] == 20_000
        assert not frozen["confirm_cents"]
        assert frozen["held_cents"] == 19_000
        assert "dispute" in frozen["issues"]
        clear = request(frozen, "release_dispute")
        assert c.post(path, headers=write(h), json=clear).status_code == 200
        final = balance(c, h, order)
        assert final["disputed_cents"] == 0
        assert final["held_cents"] == 19_000
        assert [row["kind"] for row in final["movements"]].count("dispute") == 1
        assert all(cmd["action"] != "dispute" for cmd in final["actions"])


def test_the_same_account_has_no_implicit_access_in_another_store() -> None:
    with TestClient(app, base_url=MARE) as other:
        h = login(other, MARE)
        assert other.get(base, headers=h).status_code == 403
        assert (
            other.post(
                f"{base}/{uuid4()}/events",
                headers=write(h),
                json={"action": "confirm", "amount_cents": 1, "revision": "0" * 64},
            ).status_code
            == 403
        )
    with runtime.begin() as db:
        for table in ("settlement_operators", "settlement_events"):
            assert not db.scalar(
                text("SELECT has_table_privilege(:table,'SELECT,INSERT,UPDATE,DELETE')"),
                {"table": table},
            )
        assert not db.scalar(
            text("SELECT has_function_privilege('settlement_item(uuid,uuid)','EXECUTE')")
        )


def test_refund_timeout_needs_the_original_notice_before_releasing_the_balance(
    drive: Drive,
) -> None:
    order = str(drive.paid().payment.order_id)
    claim = uuid4()
    with drive.as_actor(editor) as sales:
        sales.adjust(drive.member, claim, 3_333)
        sales.event(drive.member, uuid4(), "refund_timeout", claim)
    with TestClient(app, base_url=AURORA) as c:
        h = login(c)
        pending = balance(c, h, order)
        assert {"pending", "movement_mismatch"} <= set(pending["issues"])
        assert pending["owner"] == "financeiro"
        assert pending["pending_cents"] == 3_333
        assert pending["refunded_cents"] == 0
        assert pending["held_cents"] == 19_000
        assert not pending["confirm_cents"]
        assert not pending["reverse_cents"]
        with drive.as_actor(editor) as sales:
            sales.event(drive.member, uuid4(), "reconcile", claim)
            sales.event(drive.member, uuid4(), "refund", claim)
        cleared = balance(c, h, order)
        assert "movement_mismatch" not in cleared["issues"]
        assert cleared["pending_cents"] == 0
        assert cleared["refunded_cents"] == 3_333
        assert cleared["commission_cents"] == 833
        assert cleared["seller_cents"] == 15_834
        assert [m["kind"] for m in cleared["movements"]].count("refund") == 1


@pytest.mark.parametrize(
    ("shipping", "prior"), [(True, 0), (True, 400), (True, 1_501), (False, 0), (False, 400)]
)
def test_cancelled_delivery_keeps_only_the_uncovered_shipping_for_a_manual_refund(
    shipping: bool, prior: int
) -> None:
    with TestClient(app, base_url=AURORA) as client:
        h = login(client)
        terms = fill(client, h)
        if shipping:
            payload = {
                "action": "terms",
                "delivery": "shipping",
                "coupon": "TORCIDA10",
                "selection": None,
                "line_id": None,
                "intent": terms["intent"],
                "revision": terms["revision"],
            }
            updated = client.post("/api/cart", headers=write(h), json=payload)
            assert updated.status_code == 200
            cart = updated.json()
            assert cart["shipping_cents"] == 1500
            terms = {key: cart[key] for key in ("intent", "revision", "total_cents")} | {
                "destination": "centro"
            }
        result = client.post(orders, json=terms, headers=write(h))
        assert result.status_code == 200
        purchase = result.json()
        order = purchase["id"]
        for action in ("issue", "capture"):
            event(client, h, order, action)

        def request_refund(cents: int, line: str | None = None) -> str:
            decision = write(h)
            body = {
                "line_id": line,
                "reason": "cancel" if line else "discount",
                "quantity": 1 if line else 0,
                "amount_cents": cents,
            }
            path = f"{orders}/{order}/adjustments"
            for _ in range(2):
                assert client.post(path, headers=decision, json=body).status_code == 202
            return decision["Idempotency-Key"]

        if prior:
            event(client, h, order, "refund", request_refund(prior))
        first, second = purchase["lines"]
        event(client, h, order, "refund", request_refund(first["net_cents"], first["id"]))
        partial = balance(client, h, order)
        assert partial["shipping_refund_cents"] is None
        assert "delivery" in partial["issues"]
        assert "shipping_refund" not in partial["issues"]
        remaining = purchase["total_cents"] - prior - first["net_cents"]
        expected = min(remaining, second["net_cents"])
        current = client.get(f"{orders}/{order}", headers=h).json()
        assert current["lines"][1]["next_return_cents"] == expected
        event(client, h, order, "refund", request_refund(expected, second["id"]))
        residual = balance(client, h, order)
        due = max(0, purchase["shipping_cents"] - prior)
        assert residual["shipping_refund_cents"] == due
        assert not residual["delivered"]
        assert "delivery" not in residual["issues"]
        assert ("shipping_refund" in residual["issues"]) == bool(due)
        assert not residual["confirm_cents"]
        assert residual["held_cents"] == due - (due * 5 + 50) // 100
        assert not residual["pending_cents"]
        if due:
            key = request_refund(due)
            waiting = balance(client, h, order)
            assert waiting["pending_cents"] == due
            assert not waiting["shipping_refund_cents"]
            assert "shipping_refund" not in waiting["issues"]
            event(client, h, order, "refund", key)
        complete = balance(client, h, order)
        assert complete["refunded_cents"] == purchase["total_cents"]
        assert complete["held_cents"] == complete["confirm_cents"] == 0
        assert not complete["delivered"]
        assert not complete["issues"]


def test_covered_units_cancel_once_without_creating_a_zero_refund() -> None:
    with TestClient(app, base_url=AURORA) as client:
        h = login(client)
        receipt = client.post(orders, json=fill(client, h), headers=write(h)).json()
        order = receipt["id"]
        for action in ("issue", "capture"):
            event(client, h, order, action)
        path = f"{orders}/{order}/adjustments"
        first, second = receipt["lines"]
        cancel = {"reason": "cancel", "line_id": first["id"], "quantity": 1, "amount_cents": 0}
        assert client.post(path, headers=write(h), json=cancel).status_code == 409
        event(client, h, order, "dispute")
        assert client.post(path, headers=write(h), json=cancel).status_code == 409
        event(client, h, order, "release_dispute")
        rebate = {
            "reason": "discount",
            "quantity": 0,
            "line_id": None,
            "amount_cents": receipt["total_cents"],
        }
        key = write(h)
        granted = client.post(path, headers=key, json=rebate)
        assert granted.status_code == 202
        assert granted.json()["lines"][0]["next_return_cents"] == 0
        op = write(h)
        accepted = client.post(path, headers=op, json=cancel)
        assert accepted.status_code == 202
        assert client.post(path, headers=op, json=cancel).json() == accepted.json()
        assert client.post(path, headers=write(h), json=cancel).status_code == 409
        assert accepted.json()["payment"]["pending_cents"] == receipt["total_cents"]
        event(client, h, order, "refund", key["Idempotency-Key"])
        last = cancel | {"line_id": second["id"]}
        assert client.post(path, headers=op, json=last).status_code == 409
        assert client.post(path, headers=write(h), json=last).status_code == 202
        final = client.get(f"{orders}/{order}", headers=h).json()
        assert final["reservation"] == "released"
        assert [line["cancelled"] for line in final["lines"]] == [1, 1]
        assert len(final["payment"]["adjustments"]) == 1
        assert final["payment"]["refunded_cents"] == receipt["total_cents"]
        assert not balance(client, h, order)["issues"]


def test_two_initial_reads_of_the_same_session_share_no_write_conflict() -> None:
    # Opening two tabs may refresh last_seen simultaneously. Both reads must
    # verify that session and use the result of a single ledger query.
    ready = Barrier(2, timeout=8)

    def sync(_: object, _cursor: object, sql: str, *_args: object) -> None:
        if "UPDATE sessions s SET last_seen" in sql:
            ready.wait()

    with TestClient(app, base_url=AURORA) as first, TestClient(app, base_url=AURORA) as second:
        headers = login(first)
        second.cookies.update(first.cookies)
        sql_event.listen(engine, "before_cursor_execute", sync)
        try:
            with ThreadPoolExecutor(2) as pool:
                left, right = [
                    pool.submit(tab.get, base, headers=headers) for tab in (first, second)
                ]
                a, b = left.result(), right.result()
        finally:
            sql_event.remove(engine, "before_cursor_execute", sync)
        assert [a.status_code, b.status_code] == [200, 200]
        assert a.json() == b.json()
