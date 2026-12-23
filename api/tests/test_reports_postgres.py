"""One shop's period, reauthorized on export, without storing the file."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_catalog_postgres import mare_editor
from test_direct_orders_postgres import Doc, Headers, event, fill, orders, write
from test_factory_postgres import command, funded, issued, publish
from test_team_flow_postgres import Squad, post, read
from test_team_flow_postgres import squad as squad
from test_team_sales_postgres import Drive, editor, other, runtime, schema, scope, shop
from test_team_sales_postgres import drive as drive

from marketplace.bootstrap.api import app
from marketplace.modules.platform.tests.test_stores_http import AURORA, MARE, login

pytestmark = pytest.mark.integration
report = "/api/settlements/report"
export = "/api/settlements/exports"


def period() -> Doc:
    today = datetime.now(UTC).date()
    return {
        "start": str(today - timedelta(days=1)),
        "end": str(today + timedelta(days=1)),
        "cost_per_order_cents": 1200,
    }


def snapshot(client: TestClient, h: Headers) -> Doc:
    response = client.get(report, params=period(), headers=h)
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    result: Doc = response.json()
    assert result["currency"] == "BRL"
    return result


def test_export_reauthorizes_rechecks_snapshot_and_never_calls_payment() -> None:
    with TestClient(app, base_url=AURORA) as client, TestClient(app, base_url=MARE) as mare:
        h, rita = login(client), mare_editor(mare)
        before = snapshot(client, h)
        assert mare.get(report, params=period(), headers=rita).status_code == 403
        assert (
            client.get(report, params=period() | {"end": "2099-01-01"}, headers=h).status_code
            == 422
        )
        order = client.post(orders, json=fill(client, h), headers=write(h)).json()["id"]
        for action in ("issue", "capture"):
            payment = event(client, h, order, action)
        result = snapshot(client, h)
        sale = next(row for row in result["rows"] if row["order_id"] == order)
        assert sale["source"] == "direct"
        assert sale["sales"] == 1
        assert sale["captured_cents"] == payment["captured_cents"]
        assert result["totals"]["sales"] == before["totals"]["sales"] + 1
        assert result["totals"]["base_cost_cents"] == result["totals"]["sales"] * 1200
        assert "actor" not in str(result)
        body = period() | {"revision": result["revision"]}
        key = write(h)
        assert (
            client.post(
                export, json=body | {"revision": before["revision"]}, headers=key
            ).status_code
            == 409
        )
        assert mare.post(export, json=body, headers=write(rita)).status_code == 403
        bad_origin = key | {"Origin": MARE}
        assert client.post(export, json=body, headers=bad_origin).status_code == 403
        for _ in range(2):
            response = client.post(export, json=body, headers=key)
            assert response.status_code == 200
            assert response.json() == result
        changed = period() | {"cost_per_order_cents": 1201}
        revision = client.get(report, headers=h, params=changed).json()["revision"]
        assert (
            client.post(export, json=changed | {"revision": revision}, headers=key).status_code
            == 409
        )
        with schema.begin() as db:
            scope(db, shop)
            assert db.scalar(
                text("""
                    SELECT count(*)=1 AND bool_and(actor=:actor AND revision=:rev)
                    FROM sales_exports WHERE operation=:op AND store_id=:shop
                """),
                {
                    "actor": editor,
                    "rev": result["revision"],
                    "op": key["Idempotency-Key"],
                    "shop": shop,
                },
            )
            assert db.scalar(
                text("""
                SELECT relrowsecurity AND relforcerowsecurity AND NOT EXISTS (
                    SELECT FROM (VALUES ('grade_app'),('grade_worker'),('grade_dispatch'),
                        ('grade_review')) AS roles(r)
                    WHERE has_table_privilege(r::name,oid,'SELECT,INSERT,UPDATE,DELETE')
                ) FROM pg_class WHERE oid='sales_exports'::regclass
            """)
            )
        try:
            operator(False)
            assert client.post(export, json=body, headers=key).status_code == 403
            assert client.post(export, json=body, headers=write(h)).status_code == 403
        finally:
            operator(True)


def operator(active: bool) -> None:
    with schema.begin() as db:
        scope(db, shop)
        db.execute(
            text("UPDATE settlement_operators SET active=:active WHERE actor=:actor"),
            {"active": active, "actor": editor},
        )


def test_campaign_overdue_and_remake_cost_once_per_event(squad: Squad) -> None:
    with TestClient(app, base_url=AURORA) as client:
        path = funded(client, squad)
        desk = path + "/factory"
        board = issued(client, squad, path, 27)
        prior = snapshot(client, squad.editor.headers())
        assert any(row["source"] == "team" for row in prior["rows"])
        ref = board["campaign_id"]
        assert not any(lot["campaign_id"] == ref for lot in prior["overdue"])
        piece = board["pieces"][0]["id"]
        post(client, squad.editor, desk, command(board, "start", piece))
        publish(client, squad, path, "Arte corrigida")
        paused = read(client, squad.editor, desk)
        redo = command(paused, "remake", piece, reason="Tecido rasgado", confirmed=True, cents=355)
        post(client, squad.editor, desk, redo)
        try:
            reschedule(UUID(ref), "2020-01-02T00:00:00Z")
            current = snapshot(client, squad.editor.headers())
            assert any(lot["campaign_id"] == ref and lot["remaining"] for lot in current["overdue"])
            costs = [row for row in current["extra_costs"] if row["reference"] == ref]
            assert len(costs) == 1
            assert costs[0]["reason"] == "Tecido rasgado"
            assert current["totals"]["margin_cents"] == prior["totals"]["margin_cents"] - 355
        finally:
            reschedule(UUID(ref), "2090-06-27T08:00:00-03:00")


def reschedule(ref: UUID, at: str) -> None:
    with schema.begin() as db:
        scope(db, shop)
        db.execute(
            text("UPDATE capacity_reservations SET starts_at=:at WHERE campaign_id=:ref"),
            {"at": at, "ref": ref},
        )


def test_one_connection_loses_all_scope_after_commit_and_rollback(drive: Drive) -> None:
    query = text("SELECT sales_report(:shop,current_date,current_date,0,NULL,NULL)")
    auth = text("SELECT set_config('app.purchase_session',:proof,true)")
    proof = {"proof": drive.sessions[editor]}
    with runtime.connect() as db:
        with db.begin():
            scope(db, shop)
            db.execute(auth, proof)
            assert db.scalar(query, {"shop": shop})["shop"] == str(shop)
        scope(db, other)
        db.execute(auth, proof)
        with pytest.raises(DBAPIError) as denied:
            db.scalar(query, {"shop": other})
        db.rollback()
        assert getattr(denied.value.orig, "sqlstate", None) == "42501"
        with db.begin():
            assert db.scalar(text("SELECT nullif(current_setting('app.store_id',true),'')")) is None
            scope(db, shop)
            db.execute(auth, proof)
            assert db.scalar(query, {"shop": shop})["shop"] == str(shop)
            assert db.scalar(
                text("""
                SELECT NOT has_function_privilege('grade_dispatch',
                    'sales_report(uuid,date,date,integer,uuid,text)','EXECUTE')
            """)
            )
