"""Cases are resolved through a separate host, store credentials never authorize staff."""

import json
import os
from uuid import UUID, uuid4

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_direct_orders_postgres import Doc, Headers, event, fill, orders, paired, schema, write

from marketplace.bootstrap.api import app
from marketplace.bootstrap.database import database
from marketplace.modules.payments.public import Finance
from marketplace.modules.platform.tests.test_stores_http import AURORA, login

pytestmark = pytest.mark.integration
CENTRAL = "https://central.localhost"
session = "/api/support-session"
queue = "/api/support"
aurora = UUID(int=1)
mare = UUID(int=2)


def sign(client: TestClient, host: str | None = "aurora.localhost") -> Headers:
    credentials = {
        "email": "lia@example.test" if host else "atendimento@example.test",
        "host": host,
        "password": os.environ["DEMO_PASSWORD" if host else "SUPPORT_PASSWORD"],
    }
    response = client.post(session, headers={"Origin": CENTRAL}, json=credentials)
    assert response.status_code == 200
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "Domain=" not in response.headers["set-cookie"]
    assert response.json()["role"] == ("buyer" if host else "agent")
    return {"Origin": CENTRAL, "X-CSRF-Token": response.json()["csrf"]}


def test_support_session_never_accepts_shop_cookies_and_rechecks_the_scope() -> None:
    with TestClient(app, base_url=CENTRAL) as c, TestClient(app, base_url=AURORA) as a:
        headers = login(a)
        assert a.get(queue, headers=headers).status_code == 404
        assert c.get(session).status_code == 401
        h = sign(c)
        assert c.get(queue, headers=headers).status_code == 403
        assert c.get(queue, headers=h).status_code == 200
        assert c.get(f"{queue}/{mare}/{uuid4()}", headers=h).status_code == 404
        assert c.delete(session, headers=headers).status_code == 403
        assert c.delete(session, headers=h).status_code == 204
        assert c.get(session).status_code == 401


# Isolated sellers keep suspension of one store from changing the other test journeys.
owner = UUID(int=101)
ref = UUID(int=42)
staff = UUID(int=301)
west = UUID(int=8842)
east = UUID(int=9942)


def seed(shop: UUID, host: str, encoded: str) -> None:
    part = uuid4()
    shirt = {
        "name": "Camisa titular",
        "sku": "SAIDA-AZ",
        "size": "G",
        "id": str(part),
        "quantity": 1,
        "unit_cents": 10000,
        "net_cents": 10000,
        "print": "PRIVADO",
        "color": "blue",
    }
    payload = {"total_cents": 10000, "lines": [shirt]}
    with schema.begin() as db:
        data = {
            "shop": shop,
            "staff": staff,
            "actor": owner,
            "host": host,
            "proof": encoded,
            "ord": ref,
            "line": part,
            "details": json.dumps(payload),
        }
        statements = [
            "SELECT set_config('app.store_id',CAST(:shop AS text),true)",
            "INSERT INTO store_hosts(store_id,host,active) VALUES(:shop,:host,true)",
            "INSERT INTO stores(store_id,name) VALUES(:shop,'Vila FC')",
            """INSERT INTO members(store_id,actor,email,password_hash) VALUES
             (:shop,:actor,'lia@example.test',:proof),
             (:shop,gen_random_uuid(),'outra@example.test',:proof)""",
            "INSERT INTO demo_buyers(store_id,actor) "
            "SELECT store_id,actor FROM members WHERE store_id=:shop",
            "INSERT INTO support_roster(store_id,agent) VALUES(:shop,:staff)",
            """INSERT INTO direct_orders(store_id,id,actor,intent,revision,details)
             VALUES(:shop,:ord,:actor,gen_random_uuid(),1,CAST(:details AS jsonb))""",
            """INSERT INTO direct_operations
             VALUES(:shop,:actor,'checkout',gen_random_uuid(),'{}',:ord)""",
            """INSERT INTO stock_allocations(store_id,order_id,line_id,sku,size,quantity)
             VALUES(:shop,:ord,:line,'SAIDA-AZ','G',1)""",
        ]
        for sql in statements:
            db.execute(text(sql), data)
        charge = Finance(db, shop)
        charge.open(ref, 10000, owner)
        charge.simulate(ref, "issue", uuid4())
        if shop == east:
            # A second purchase has no case when a security incident blocks its owner.
            retry = data | {"ord": UUID(int=43), "line": uuid4()}
            shirt["id"] = str(retry["line"])
            retry["details"] = json.dumps(payload)
            for sql in statements[-3:]:
                db.execute(text(sql), retry)
            charge.open(UUID(int=43), 10000, owner)
            charge.simulate(UUID(int=43), "issue", uuid4())


def suspend(shop: UUID, cause: str) -> None:
    with schema.begin() as db:
        db.execute(
            text("UPDATE store_hosts SET active=false,suspension_reason=:why WHERE store_id=:shop"),
            {"shop": shop, "why": cause},
        )


def access(case: str) -> Doc:
    return {
        "action": "access",
        "case_id": case,
        "note": "Conferência da solicitação",
        "password": os.environ["SUPPORT_PASSWORD"],
    }


def send(client: TestClient, h: Headers, path: str, data: Doc) -> Doc:
    request = write(h)
    first = client.post(path, headers=request, json=data)
    assert first.status_code == 202, first.status_code
    second = client.post(path, headers=request, json=data)
    assert second.status_code == 202
    assert first.json() == second.json()
    result: Doc = first.json()
    return result


def test_b4_d2_suspended_shop_same_reference_late_payment_d4_two_discount_decisions() -> None:
    encoded = PasswordHasher().hash(os.environ["DEMO_PASSWORD"])
    seed(west, "oeste.localhost", encoded)
    seed(east, "leste.localhost", encoded)
    suspend(west, "commercial")
    with (
        TestClient(app, base_url=CENTRAL) as holder,
        TestClient(app, base_url=CENTRAL) as operator,
    ):
        owned = sign(holder, "oeste.localhost")
        allowed = sign(operator, None)
        suspended_path = f"{queue}/{west}/{ref}"
        issue = {"action": "open", "topic": "payment", "note": "A compra foi paga uma vez"}
        opened = send(holder, owned, suspended_path, issue)
        assert opened["charge_state"] == "held"
        case = opened["item"]["case_id"]
        send(operator, allowed, suspended_path, access(case))
        premature = {"action": "resolve", "case_id": case, "note": "Aguardando captura"}
        assert (
            operator.post(suspended_path, headers=write(allowed), json=premature).status_code == 409
        )
    late = uuid4()
    worker = database("grade_worker", "WORKER_PASSWORD")
    for _ in range(2):
        with worker.begin() as db:
            db.execute(text("SELECT set_config('app.store_id',:s,true)"), {"s": str(west)})
            paid = Finance(db, west).simulate(ref, "capture", late)
            assert paid.status == "resolution"
            assert paid.captured_cents == paid.pending_cents == 10000
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:s,true)"), {"s": str(east)})
        assert Finance(db, east).simulate(ref, "capture", uuid4()).status == "paid"

    with (
        TestClient(app, base_url=CENTRAL) as buyer,
        TestClient(app, base_url=CENTRAL) as desk,
        TestClient(app, base_url=CENTRAL) as other,
        TestClient(app, base_url=CENTRAL) as coworker,
    ):
        h = sign(buyer, "oeste.localhost")
        right = sign(other, "leste.localhost")
        agent = sign(desk, None)
        extra = sign(coworker, None)
        path = f"{queue}/{west}/{ref}"
        twin = f"{queue}/{east}/{ref}"
        assert buyer.get(twin, headers=h).status_code == 404
        assert other.get(path, headers=right).status_code == 404
        assert buyer.get(path, headers=h).json()["item"]["number"] == 42
        assert other.get(twin, headers=right).json()["item"]["number"] == 42
        assert desk.get(path, headers=agent).status_code == 403
        detail = buyer.get(path, headers=h).json()
        assert "PRIVADO" not in str(detail)
        assert "seller_cents" not in detail["payment"]
        case = detail["item"]["case_id"]
        assert desk.get(path, headers=agent).status_code == 403
        send(desk, agent, path, access(case))
        assert coworker.get(path, headers=extra).status_code == 403
        assert desk.get(twin, headers=agent).status_code == 404
        original = detail["payment"]["adjustments"][0]
        resolve = {"action": "resolve", "case_id": case, "note": "Devolução devida concluída"}
        assert desk.post(path, headers=write(agent), json=resolve).status_code == 409
        refund = {"action": "refund", "case_id": case, "adjustment_id": original["id"]}
        resolved = send(desk, agent, path, refund)
        assert resolved["payment"]["refunded_cents"] == 10000
        assert resolved["payment"]["pending_cents"] == 0
        send(desk, agent, path, resolve)
        closed = buyer.get(path, headers=h).json()
        assert closed["item"]["case_state"] == "resolved"
        assert closed["payment"]["attempt_id"] == detail["payment"]["attempt_id"]
        assert len(closed["payment"]["adjustments"]) == 1
        assert "Conferência da solicitação" not in str(closed)
        assert other.get(twin, headers=right).json()["payment"]["net_cents"] == 10000
        another = send(other, right, twin, issue)["item"]["case_id"]
        send(desk, agent, twin, access(another))
        discount = {
            "case_id": another,
            "action": "adjust",
            "reason": "discount",
            "amount_cents": 3000,
        }
        assert other.post(twin, headers=write(right), json=discount).status_code == 403
        for count in (1, 2):
            adjusted = send(desk, agent, twin, discount)
            claims = adjusted["payment"]["adjustments"]
            assert len(claims) == count
            finished = send(
                desk,
                agent,
                twin,
                {"action": "refund", "case_id": another, "adjustment_id": claims[-1]["id"]},
            )
            assert finished["payment"]["refunded_cents"] == 3000 * count
        assert finished["payment"]["net_cents"] == 4000
        assert len({c["id"] for c in claims}) == 2
        stranger = {
            "email": "outra@example.test",
            "host": "leste.localhost",
            "password": os.environ["DEMO_PASSWORD"],
        }
        logged = buyer.post(session, headers={"Origin": CENTRAL}, json=stranger)
        assert logged.status_code == 200
        alien = {"X-CSRF-Token": logged.json()["csrf"]}
        assert buyer.get(twin, headers=alien).status_code == 404
        assert buyer.get(queue, headers=alien).json()["items"] == []
        suspend(east, "security")
        assert other.get(session).status_code == 401
        assert desk.get(session).status_code == 401
        fresh = sign(desk, None)
        assert desk.post(twin, headers=write(fresh), json=access(another)).status_code == 403
        send(desk, fresh, twin, access(another) | {"verified": True})
        first_incident(desk, fresh)


@pytest.mark.parametrize("covered", [False, True])
def test_d1_two_agents_one_line_and_expired_access_even_for_a_replay(covered: bool) -> None:
    with (
        TestClient(app, base_url=AURORA) as shop,
        TestClient(app, base_url=CENTRAL) as buyer,
        TestClient(app, base_url=CENTRAL) as a,
        TestClient(app, base_url=CENTRAL) as b,
    ):
        actor = login(shop)
        receipt = shop.post(orders, json=fill(shop, actor), headers=write(actor)).json()
        order = receipt["id"]
        event(shop, actor, order, "issue")
        event(shop, actor, order, "capture")
        path = f"{queue}/{aurora}/{order}"
        h = sign(buyer)
        first, second = sign(a, None), sign(b, None)
        opened = send(
            buyer,
            h,
            path,
            {"action": "open", "topic": "return", "note": "Retirar apenas uma branca"},
        )
        case = opened["item"]["case_id"]
        line = opened["lines"][-1]
        permit = access(case)
        grant = write(first)
        assert a.post(path, headers=grant, json=permit).status_code == 202
        send(b, second, path, permit)
        if covered:
            discounted = send(
                a,
                first,
                path,
                {
                    "case_id": case,
                    "action": "adjust",
                    "reason": "discount",
                    "amount_cents": receipt["total_cents"],
                },
            )
            line = discounted["lines"][-1]
            assert line["next_return_cents"] == 0
        cancel = {
            "action": "adjust",
            "reason": "cancel",
            "line_id": line["id"],
            "quantity": 1,
            "amount_cents": line["next_return_cents"],
            "case_id": case,
        }
        attempts = paired(a, b, path, [first, second], [cancel, cancel])
        assert sorted(code for code, _ in attempts) == [202, 409]
        detail = buyer.get(path, headers=h).json()
        assert [piece["cancelled"] for piece in detail["lines"]] == [0, 1]
        expected = receipt["total_cents"] if covered else line["next_return_cents"]
        assert detail["payment"]["pending_cents"] == expected
        assert len(detail["payment"]["adjustments"]) == 1
        with schema.begin() as db:
            db.execute(text("SELECT set_config('app.store_id',:s,true)"), {"s": str(aurora)})
            db.execute(
                text("""UPDATE support_access SET expires_at=clock_timestamp()
                WHERE store_id=:s AND order_id=:o"""),
                {"s": aurora, "o": order},
            )
        assert a.get(path, headers=first).status_code == 403
        assert a.post(path, headers=grant, json=permit).status_code == 403
        assert b.post(path, headers=write(second), json=cancel).status_code == 403
        assert buyer.get(path, headers=h).status_code == 200


def first_incident(desk: TestClient, agent: Headers) -> None:
    path = f"{queue}/incident"
    request = write(agent)
    incident = {
        "host": "leste.localhost",
        "number": 43,
        "topic": "payment",
        "verified": True,
        "note": "Conferido por canal externo",
        "password": os.environ["SUPPORT_PASSWORD"],
    }
    checks: list[tuple[Doc, int]] = [
        ({"verified": False}, 403),
        ({"password": "invalid"}, 403),
        ({"host": "oeste.localhost"}, 404),
        ({"number": 44}, 404),
        ({"number": 42}, 409),
    ]
    for changes, status in checks:
        assert desk.post(path, headers=request, json=incident | changes).status_code == status
    item = send(desk, agent, path, incident)
    assert item["case_state"] == "open"
    assert item["accessible"]
    assert item["number"] == 43
    assert item["store_id"] == str(east)
    assert item["security"]
    assert item["access_until"]
    assert desk.post(path, headers=write(agent), json=incident).status_code == 409
    lookup = f"{queue}/{east}/{UUID(int=43)}"
    view = desk.get(lookup, headers=agent).json()
    assert [e["action"] for e in view["history"]] == ["open", "access"]
    assert view["history"][-1]["note"] == incident["note"]
    assert view["charge_state"] == "expiring"
