import os
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from marketplace.bootstrap.api import app, engine
from marketplace.bootstrap.database import database
from marketplace.modules.platform.tests.test_stores_http import AURORA, EDIT, MARE, login

pytestmark = pytest.mark.integration
schema = database("grade_schema", "MIGRATION_PASSWORD")
path = "/api/session"
aurora = UUID(int=1)
mare = UUID(int=2)
actor = UUID(int=101)


def change_access(active: bool, edit: bool) -> None:
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:store,true)"), {"store": str(aurora)})
        db.execute(
            text("""
        UPDATE members SET active=:active,can_edit=:edit WHERE store_id=:store AND actor=:actor
        """),
            {"store": aurora, "actor": actor, "active": active, "edit": edit},
        )


def test_same_person_has_separate_sessions_and_permissions_per_host() -> None:
    with TestClient(app, base_url=AURORA) as a, TestClient(app, base_url=MARE) as b:
        assert a.get(path).status_code == 401
        a_headers = login(a)
        assert a.get(path, headers={"Host": "mare.localhost"}).status_code == 401
        b_headers = login(b, MARE)
        for client, host, role, headers in (
            (a, "aurora.localhost", "editor", a_headers),
            (b, "mare.localhost", "viewer", b_headers),
        ):
            response = client.get(path)
            assert response.status_code == 200
            payload = response.json()
            matches = payload.pop("csrf", None) == headers["X-CSRF-Token"]
            assert matches
            assert payload == {"host": host, "role": role}
            assert "no-store" in response.headers["cache-control"]
        assert b.get(EDIT).status_code == 403
        assert (
            b.delete(
                path, headers=b_headers | {"X-CSRF-Token": a_headers["X-CSRF-Token"]}
            ).status_code
            == 403
        )
        assert b.delete(path, headers=b_headers).status_code == 204
        assert b.get(path).status_code == 401
        assert a.get(path).status_code == 200


def test_logout_revokes_only_the_selected_session_in_storage() -> None:
    def count() -> int:
        with schema.begin() as db:
            db.execute(
                text("SELECT set_config('app.store_id',:store,true)"), {"store": str(aurora)}
            )
            return int(
                db.scalar(
                    text("SELECT count(*) FROM sessions WHERE store_id=:shop AND actor=:actor"),
                    {"shop": aurora, "actor": actor},
                )
            )

    with TestClient(app, base_url=AURORA) as first, TestClient(app, base_url=AURORA) as second:
        initial = count()
        headers = login(first)
        login(second)
        assert count() == initial + 2
        assert first.delete(path, headers=headers).status_code == 204
        assert count() == initial + 1
        assert second.get(path).status_code == 200


def test_role_change_revokes_all_old_sessions_before_promotion_or_return() -> None:
    with (
        TestClient(app, base_url=AURORA) as client,
        TestClient(app, base_url=AURORA) as other,
        TestClient(app, base_url=MARE) as neighbor,
    ):
        old = login(client)
        login(other)
        login(neighbor, MARE)
        try:
            change_access(True, False)
            assert client.get(path).status_code == 401
            assert other.get(EDIT).status_code == 401
            assert neighbor.get(path).status_code == 200
            login(client)
            assert client.get(path).json()["role"] == "viewer"
            assert client.get(EDIT).status_code == 403
            change_access(True, True)
            assert client.get(EDIT).status_code == 401
            login(client)
            assert client.get(EDIT).status_code == 200
            assert client.delete(path, headers=old).status_code == 403
            change_access(False, False)
            assert client.get(path).status_code == 401
            response = client.post(
                path,
                headers={"Origin": AURORA},
                json={"email": "lia@example.test", "password": os.environ["DEMO_PASSWORD"]},
            )
            assert response.status_code == 401
            assert response.json()["code"] == "login_required"
            change_access(True, True)
            assert client.get(path).status_code == 401
            assert neighbor.get(path).status_code == 200
        finally:
            change_access(True, True)


def test_expiry_is_checked_before_reporting_a_role() -> None:
    with TestClient(app, base_url=AURORA) as client:
        for field, age in (("started", "8 hours"), ("last_seen", "30 minutes")):
            login(client)
            with schema.begin() as db:
                db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(aurora)})
                db.execute(
                    text(f"UPDATE sessions SET {field}=now()-cast(:age as interval)"), {"age": age}
                )
            assert client.get(path).status_code == 401


def test_login_and_permission_changes_have_an_order() -> None:
    with engine.begin() as signing_in:
        signing_in.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(aurora)})
        assert (
            signing_in.scalar(text("SELECT actor FROM login_candidate('lia@example.test')"))
            == actor
        )
        with schema.begin() as admin:
            admin.execute(text("SET LOCAL lock_timeout='150ms'"))
            admin.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(aurora)})
            with pytest.raises(DBAPIError) as blocked:
                admin.execute(
                    text("UPDATE members SET can_edit=false WHERE actor=:actor"), {"actor": actor}
                )
            assert getattr(blocked.value.orig, "sqlstate", None) == "55P03"
