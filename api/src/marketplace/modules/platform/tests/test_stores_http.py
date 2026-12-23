import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from marketplace.bootstrap.api import app, engine

pytestmark = pytest.mark.integration
AURORA = "https://aurora.localhost"
MARE = "https://mare.localhost"
EDIT = "/api/store"
PUBLIC = "/api/storefront"


def login(client: TestClient, origin: str = AURORA) -> dict[str, str]:
    response = client.post(
        "/api/session",
        headers={"Origin": origin},
        json={"email": "lia@example.test", "password": os.environ["DEMO_PASSWORD"]},
    )
    assert response.status_code == 200
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "Secure" in response.headers["set-cookie"]
    assert "Domain=" not in response.headers["set-cookie"]
    return {
        "Origin": origin,
        "X-CSRF-Token": response.json()["csrf"],
        "Idempotency-Key": str(uuid4()),
    }


def test_resolve_only_active_hosts_without_trusting_forwarded_headers() -> None:
    with TestClient(app, base_url=MARE) as client:
        public = client.get(PUBLIC, headers={"X-Forwarded-Host": "aurora.localhost"})
        assert public.json() == {"name": "Maré"}
        assert client.get(PUBLIC, headers={"Host": "desconhecida.localhost"}).status_code == 404
        assert client.get(EDIT).status_code == 401
        assert client.get(PUBLIC, headers={"Host": "suspensa.localhost"}).status_code == 404


def test_edit_checks_origin_csrf_session_and_extra_fields() -> None:
    with TestClient(app, base_url=AURORA) as client:
        headers = login(client)
        response = client.get(EDIT)
        assert response.status_code == 200
        headers["If-Match"] = response.headers["etag"]
        for change in ({"Origin": MARE}, {"X-CSRF-Token": "invalid"}):
            assert (
                client.patch(EDIT, headers=headers | change, json={"name": "Nova"}).status_code
                == 403
            )
        assert (
            client.patch(EDIT, headers=headers, json={"name": "Nova", "tenant_id": 42}).status_code
            == 422
        )
        assert client.get(EDIT, headers={"Host": "mare.localhost"}).status_code == 401
        assert client.get(EDIT).headers["etag"] == headers["If-Match"]


def test_single_etag_idempotency_and_loss_of_authorization() -> None:
    with TestClient(app, base_url=AURORA) as client:
        headers = login(client)
        tag = client.get(EDIT).headers["etag"]
        body = {"name": "Aurora Orla"}
        for value, expected in (
            (None, 428),
            ("*", 400),
            (f'{tag}, "other"', 400),
            ("W/" + tag, 412),
            ('"old"', 412),
        ):
            sent = headers if value is None else headers | {"If-Match": value}
            response = client.patch(EDIT, headers=sent, json=body)
            assert response.status_code == expected
            assert response.json()["trace_id"]
            assert client.get(EDIT).headers["etag"] == tag
        original = headers | {"If-Match": tag}
        saved = client.patch(EDIT, headers=original, json=body)
        assert saved.status_code == 200
        second_tag = saved.headers["etag"]
        assert second_tag != tag
        assert client.get(PUBLIC).json() == body
        changed = headers | {"If-Match": second_tag}
        conflict = client.patch(EDIT, headers=changed, json=body)
        assert conflict.status_code == 409
        assert conflict.json()["code"] == "key_conflict"
        assert (
            client.patch(
                EDIT, headers=original | {"Idempotency-Key": str(uuid4())}, json=body
            ).status_code
            == 412
        )
        further = client.patch(
            EDIT, headers=changed | {"Idempotency-Key": str(uuid4())}, json={"name": "Aurora FC"}
        )
        assert further.status_code == 200
        replay = client.patch(EDIT, headers=original, json=body)
        assert (replay.json(), replay.headers["etag"]) == (saved.json(), second_tag)
        assert client.get(EDIT).headers["etag"] == further.headers["etag"]
        assert client.delete("/api/session", headers=headers).status_code == 204
        assert client.patch(EDIT, headers=original, json=body).status_code == 401


def test_two_sessions_one_winner() -> None:
    barrier = Barrier(2, timeout=8)

    def change(name: str) -> int:
        with TestClient(app, base_url=AURORA) as client:
            headers = login(client)
            headers["If-Match"] = client.get(EDIT).headers["etag"]
            barrier.wait()
            return client.patch(EDIT, headers=headers, json={"name": name}).status_code

    with ThreadPoolExecutor(max_workers=2) as team:
        assert sorted(team.map(change, ["Aurora Clube", "Aurora da Orla"])) == [200, 412]


def test_connection_never_keeps_context_and_cannot_write_across_stores() -> None:
    with engine.connect() as db:
        with db.begin():
            assert db.scalar(text("SELECT current_user")) == "grade_app"
            assert db.scalar(text("SELECT count(*) FROM stores")) == 0
            assert not db.scalar(
                text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname=current_user")
            )
        for host in ("aurora.localhost", "mare.localhost"):
            with db.begin():
                db.execute(
                    text(
                        "SELECT set_config('app.store_id',store_id::text,true) "
                        "FROM active_hosts WHERE host=:host"
                    ),
                    {"host": host},
                )
                assert db.scalar(text("SELECT count(*) FROM stores")) == 1
                expected = ["ana@example.test", "bia@example.test", "lia@example.test"]
                if host == "mare.localhost":
                    expected.append("rita@example.test")
                else:
                    expected.append("vera@example.test")
                assert (
                    list(db.scalars(text("SELECT email FROM members ORDER BY email"))) == expected
                )
            with db.begin():
                assert db.scalar(text("SELECT count(*) FROM members")) == 0

        with db.begin():
            db.execute(
                text(
                    "SELECT set_config('app.store_id',store_id::text,true) "
                    "FROM active_hosts WHERE host='aurora.localhost'"
                )
            )
            with pytest.raises(DBAPIError) as denied:
                db.execute(
                    text("""
                  INSERT INTO sessions(store_id,actor,token,csrf)
                  SELECT store_id,gen_random_uuid(),'wrong','wrong'
                  FROM active_hosts WHERE host='mare.localhost'
                """)
                )
            assert getattr(denied.value.orig, "sqlstate", None) == "42501"
            db.rollback()


def test_same_account_without_edit_role_is_refused() -> None:
    with TestClient(app, base_url=MARE) as client:
        headers = login(client, MARE)
        assert client.get(EDIT).status_code == 403
        headers["If-Match"] = '"untrusted"'
        reply = client.patch(EDIT, headers=headers, json={"name": "Aurora"})
        assert reply.status_code == 403
        assert client.get(PUBLIC).json() == {"name": "Maré"}


def test_repeat_with_two_header_fields_and_invalid_body_is_not_a_precondition_error() -> None:
    with TestClient(app, base_url=AURORA) as client:
        headers = login(client)
        current = client.get(EDIT)
        etag = current.headers["etag"]
        duplicated = [*headers.items(), ("If-Match", etag), ("If-Match", etag)]
        response = client.patch(EDIT, headers=duplicated, json={"name": "Nova"})
        assert response.status_code == 400
        assert response.json()["code"] == "unsupported_revision"
        response = client.patch(EDIT, headers=headers, json={"role": "injected-value"})
        assert response.status_code == 422
        assert response.headers["content-type"] == "application/problem+json"
        assert "injected-value" not in response.text
        assert client.get(EDIT).headers["etag"] == etag
