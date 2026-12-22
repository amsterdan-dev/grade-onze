import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from marketplace.bootstrap.api import app, engine, postgres
from marketplace.bootstrap.database import database
from marketplace.modules.commerce.application.catalog import CatalogDenied
from marketplace.modules.commerce.infrastructure.catalog import CatalogRepository
from marketplace.modules.platform.public import StoreAccess
from marketplace.modules.platform.tests.test_stores_http import AURORA, MARE, login

pytestmark = pytest.mark.integration
schema = database("grade_schema", "MIGRATION_PASSWORD")
catalog = "/api/catalog"
display = "/api/display-offer"
purchases = "/api/demo-purchases"
first, second = UUID(int=1), UUID(int=2)
lia, rita = UUID(int=101), UUID(int=102)
type Headers = dict[str, str]
type Document = dict[str, object]


def mare_editor(client: TestClient) -> Headers:
    reply = client.post(
        "/api/session",
        headers={"Origin": MARE},
        json={"email": "rita@example.test", "password": os.environ["DEMO_PASSWORD"]},
    )
    assert reply.status_code == 200
    return {
        "Origin": MARE,
        "X-CSRF-Token": reply.json()["csrf"],
        "Idempotency-Key": str(uuid4()),
    }


def read(client: TestClient, headers: Headers) -> Document:
    response = client.get(catalog, headers=headers)
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    state: Document = response.json()
    assert set(state) == {"host", "sku", "revision", "published", "draft", "sizes", "held"}
    assert state["held"] is False
    assert state["sizes"] == ["P", "M", "G", "GG"]
    assert state["host"] == client.base_url.host
    assert state["sku"] == "ORLA-27"
    return state


def change(
    client: TestClient, headers: Headers, state: Document, action: str, entry: object = None
) -> Document:
    previous = state["revision"]
    assert isinstance(previous, int)
    reply = client.post(
        catalog,
        headers=headers | {"Idempotency-Key": str(uuid4())},
        json={"action": action, "revision": previous, "entry": entry},
    )
    assert reply.status_code == 200
    assert "no-store" in reply.headers["cache-control"]
    updated: Document = reply.json()
    assert updated["revision"] == previous + 1
    assert read(client, headers) == updated
    return updated


def test_only_the_commercial_editor_of_this_host_can_read_and_submit() -> None:
    with TestClient(app, base_url=AURORA) as client, TestClient(app, base_url=MARE) as guest:
        attempted = {"Origin": AURORA, "X-CSRF-Token": "bad", "Idempotency-Key": str(uuid4())}
        item = {"name": "Edição de inverno", "unit_cents": 17190}
        body = {"action": "save", "entry": item, "revision": 1}
        assert client.get(catalog, headers=attempted).status_code == 401
        assert client.post(catalog, headers=attempted, json=body).status_code == 401
        valid = login(client)
        before = read(client, valid)
        body["revision"] = before["revision"]
        assert client.get(catalog, headers=attempted).status_code == 403
        assert client.post(catalog, headers=attempted, json=body).status_code == 403
        foreign = valid | {"Origin": MARE}
        assert client.post(catalog, headers=foreign, json=body).status_code == 403
        suspended = valid | {"Host": "suspensa.localhost"}
        assert client.get(catalog, headers=suspended).status_code == 404
        reader = login(guest, MARE)
        assert guest.get(catalog, headers=reader).status_code == 403
        assert guest.post(catalog, headers=reader, json=body).status_code == 403
        for field in ("Idempotency-Key", "X-CSRF-Token"):
            repeated = [*valid.items(), (field, valid[field])]
            assert client.post(catalog, headers=repeated, json=body).status_code == 403
        invalid: list[Document] = [
            {"actor": str(rita)},
            {"store_id": str(second)},
            {"revision": True},
            {"entry": item | {"sku": "OUTRA"}},
            {"entry": item | {"name": "   "}},
            {"entry": item | {"unit_cents": True}},
            {"entry": item | {"unit_cents": "100"}},
            {"entry": item | {"unit_cents": 0}},
            {"entry": item | {"unit_cents": 10_000_000}},
        ]
        for extra in invalid:
            assert client.post(catalog, headers=valid, json=body | extra).status_code == 422
        assert read(client, valid) == before


def check_replay_in_database(
    client: TestClient, headers: Headers, revision: int, winner: Document
) -> None:
    # The HTTP service normally looks up the receipt before calling change_catalog.
    # Exercise the database guard independently with the same authenticated session.
    with engine.connect() as db:
        identity = (client.cookies["__Host-grade"], headers["X-CSRF-Token"])
        store, actor = StoreAccess(postgres).resolve(db, "aurora.localhost", identity)
        sql = text("""
            SELECT revision FROM change_catalog(
                :store,:actor,:operation,'save',:revision,:name,:unit_cents
            )
        """)
        params = winner | {
            "store": store,
            "actor": actor,
            "operation": UUID(headers["Idempotency-Key"]),
            "revision": revision,
        }
        assert db.scalar(sql, params) == revision + 1
        with pytest.raises(DBAPIError) as conflict:
            db.execute(sql, params | {"unit_cents": 15003})
        error = conflict.value.orig
        assert getattr(error, "sqlstate", None) == "23514"
        assert getattr(getattr(error, "diag", None), "constraint_name", None) == "catalog_conflict"


def test_concurrent_drafts_have_one_winner_and_replay_needs_current_authorization() -> None:
    contenders: list[Document] = [
        {"name": "Camisa do litoral", "unit_cents": 15001},
        {"name": "Camisa das ondas", "unit_cents": 15002},
    ]
    with (
        TestClient(app, base_url=AURORA) as left,
        TestClient(app, base_url=AURORA) as right,
        TestClient(app, base_url=MARE) as neighbor,
    ):
        editors = [left, right]
        headers = [login(client) for client in editors]
        other = mare_editor(neighbor)
        untouched = read(neighbor, other)
        public = left.get(display).json()
        current = read(left, headers[0])
        revision = current["revision"]
        assert isinstance(revision, int)
        bodies = [{"action": "save", "revision": revision, "entry": x} for x in contenders]
        barrier = Barrier(2, timeout=15)

        def save(index: int) -> int:
            barrier.wait()
            reply = editors[index].post(catalog, headers=headers[index], json=bodies[index])
            return reply.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(save, [0, 1]))
        assert sorted(results) == [200, 409]
        winner = results.index(200)
        body = bodies[winner]
        key = headers[winner]["Idempotency-Key"]
        saved = read(right, headers[1])
        assert saved == current | {"revision": revision + 1, "draft": contenders[winner]}
        assert read(neighbor, other) == untouched
        assert left.get(display).json() == public
        copy = headers[1] | {"Idempotency-Key": key}
        assert right.post(catalog, headers=copy, json=body).json() == saved
        assert right.post(catalog, headers=copy, json=bodies[1 - winner]).status_code == 409
        check_replay_in_database(right, copy, revision, contenders[winner])

        def allow(active: bool) -> None:
            with schema.begin() as db:
                db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(first)})
                updated = db.execute(
                    text("UPDATE catalog_publishers SET active=:active WHERE actor=:actor"),
                    {"active": active, "actor": lia},
                )
                assert updated.rowcount == 1

        allow(False)
        try:
            assert left.get(catalog, headers=headers[0]).status_code == 401
            assert right.post(catalog, headers=copy, json=body).status_code == 401
            blocked = login(left) | {"Idempotency-Key": key}
            assert left.get("/api/store").status_code == 200
            assert left.get(catalog, headers=blocked).status_code == 403
            assert left.post(catalog, headers=blocked, json=body).status_code == 403
            assert read(neighbor, other) == untouched
        finally:
            allow(True)
        assert left.get(catalog, headers=blocked).status_code == 401
        assert read(left, login(left)) == saved


def test_publishing_and_withdrawal_protect_accepted_prices_and_draft_visibility() -> None:
    with (
        TestClient(app, base_url=MARE) as editor,
        TestClient(app, base_url=MARE) as buyer,
        TestClient(app, base_url=AURORA) as neighbor,
    ):
        staff = mare_editor(editor)
        private = login(buyer, MARE)
        original = read(editor, staff)
        other = neighbor.get(display).json()
        before = buyer.get(display).json()["offer"]
        initial = {"name": before["name"], "unit_cents": before["unit_cents"]}
        assert original["published"] == initial
        next_entry = {"name": "Camisa visitante da Maré", "unit_cents": 18990}
        saved = change(editor, staff, original, "save", next_entry)
        assert saved["draft"] == next_entry
        assert saved["published"] == initial
        assert buyer.get(display).json()["offer"] == before

        line = {
            "offer_id": before["id"],
            "sku": before["sku"],
            "revision": before["revision"],
            "size": "GG",
            "quantity": 4,
        }
        response = buyer.post(purchases, headers=private, json=line)
        assert response.status_code == 200
        receipt = response.json()
        assert receipt["total_cents"] == 4 * initial["unit_cents"]
        assert receipt["name"] == initial["name"]

        publish = {"action": "publish", "revision": saved["revision"], "entry": None}
        reply = editor.post(catalog, headers=staff, json=publish)
        assert reply.status_code == 200
        published = reply.json()
        assert published["published"] == next_entry
        assert published["draft"] is None
        revision = saved["revision"]
        assert isinstance(revision, int)
        assert published["revision"] == revision + 1
        now = buyer.get(display).json()["offer"]
        assert now == before | next_entry | {"revision": before["revision"] + 1}
        fresh = private | {"Idempotency-Key": str(uuid4())}
        assert buyer.post(purchases, headers=fresh, json=line).status_code == 409
        missing = publish | {"revision": published["revision"]}
        new_key = staff | {"Idempotency-Key": str(uuid4())}
        assert editor.post(catalog, headers=new_key, json=missing).status_code == 409

        removed = change(editor, staff, published, "withdraw")
        assert removed["published"] is None
        assert removed["draft"] == next_entry
        assert buyer.get(display).json() == {"purchases_enabled": True, "offer": None}
        assert buyer.post(purchases, headers=private, json=line).json() == receipt
        assert editor.post(catalog, headers=staff, json=publish).json() == published
        assert read(editor, staff) == removed
        assert buyer.get(display).json()["offer"] is None

        visible = change(editor, staff, removed, "publish")
        prepared = change(editor, staff, visible, "save", initial)
        held = change(editor, staff, prepared, "withdraw")
        assert held["draft"] == initial
        restored = change(editor, staff, held, "publish")
        assert restored["published"] == initial
        assert restored["draft"] is None
        assert neighbor.get(display).json() == other
        final = buyer.get(display).json()["offer"]
        assert final["revision"] > now["revision"]
        assert final == before | {"revision": final["revision"]}
        assert buyer.post(purchases, headers=fresh, json=line).status_code == 409
        assert receipt in buyer.get(purchases, headers=private).json()["purchases"]


def test_database_does_not_accept_a_known_editor_without_a_session() -> None:
    with engine.connect() as db:
        context = db.scalar(text("SELECT nullif(current_setting('app.purchase_session',true),'')"))
        assert context is None
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(second)})
        with pytest.raises(CatalogDenied):
            CatalogRepository(db, second).lock(rita)
