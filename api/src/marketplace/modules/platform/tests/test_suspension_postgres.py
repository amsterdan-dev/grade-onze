from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from marketplace.bootstrap.api import app, engine
from marketplace.bootstrap.database import database
from marketplace.modules.platform.tests.test_stores_http import AURORA, EDIT, MARE, PUBLIC, login

pytestmark = pytest.mark.integration
schema = database("grade_schema", "MIGRATION_PASSWORD")
aurora = UUID(int=1)


@pytest.mark.parametrize("reason", ["security", "commercial"])
def test_suspension_revokes_sessions_and_never_reopens_an_old_session(reason: str) -> None:
    with TestClient(app, base_url=AURORA) as client, TestClient(app, base_url=MARE) as other:
        headers = login(client)
        remote = login(other, MARE)
        before = client.get(EDIT)
        assert before.status_code == 200
        with schema.begin() as db:
            other_id = str(UUID(int=2))
            db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": other_id})
            db.execute(
                text(
                    "UPDATE store_hosts SET active=false,suspension_reason=:reason "
                    "WHERE store_id=:id"
                ),
                {"id": aurora, "reason": reason},
            )
            assert db.scalar(text("SELECT current_setting('app.store_id')")) == other_id
        try:
            assert client.get(PUBLIC).status_code == 404
            assert client.get(EDIT).status_code == 404
            assert (
                client.patch(
                    EDIT,
                    headers=headers | {"If-Match": before.headers["etag"]},
                    json={"name": "Closed"},
                ).status_code
                == 404
            )
            assert other.get(PUBLIC).status_code == 200
            assert other.delete("/api/session", headers=remote).status_code == 204
        finally:
            with schema.begin() as db:
                db.execute(
                    text(
                        "UPDATE store_hosts SET active=true,suspension_reason=NULL "
                        "WHERE store_id=:id"
                    ),
                    {"id": aurora},
                )
        assert client.get(PUBLIC).json() == {"name": before.json()["name"]}
        assert client.get(EDIT).status_code == 401


def test_store_account_cannot_moderate_itself_or_read_a_reason() -> None:
    for statement in (
        "UPDATE store_hosts SET active=false",
        "SELECT suspension_reason FROM store_hosts",
    ):
        with engine.begin() as db, pytest.raises(DBAPIError) as denied:
            db.execute(text(statement))
        assert getattr(denied.value.orig, "sqlstate", None) == "42501"


def test_cannot_skip_the_reason_or_open_a_store_with_an_active_incident() -> None:
    for change in (
        "active=false",
        "suspension_reason='security'",
        "active=false,suspension_reason='unknown'",
    ):
        with schema.begin() as db, pytest.raises(DBAPIError) as denied:
            db.execute(text(f"UPDATE store_hosts SET {change} WHERE store_id=:id"), {"id": aurora})
        assert getattr(denied.value.orig, "sqlstate", None) == "23514"


def test_active_request_and_moderation_are_serialized() -> None:
    with engine.begin() as reading:
        assert reading.scalar(text("SELECT resolve_active_host('aurora.localhost')")) == aurora
        with schema.begin() as db:
            db.execute(text("SET LOCAL lock_timeout='150ms'"))
            with pytest.raises(DBAPIError) as blocked:
                db.execute(
                    text("""
              UPDATE store_hosts SET active=false,suspension_reason='commercial' WHERE store_id=:id
            """),
                    {"id": aurora},
                )
        assert getattr(blocked.value.orig, "sqlstate", None) == "55P03"
        assert reading.scalar(text("SELECT resolve_active_host('mare.localhost')")) == UUID(int=2)
