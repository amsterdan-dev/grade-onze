from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from marketplace.bootstrap.api import app, engine
from marketplace.bootstrap.database import database

pytestmark = pytest.mark.integration
central = "https://central.localhost"
path = "/api/seller-applications"
schema = database("grade_schema", "MIGRATION_PASSWORD")


def proposal() -> dict[str, str]:
    return {
        "name": "  União do Vale ",
        "label": "UNIAO-VALE",
        "contact": f"{uuid4().hex}@example.test",
    }


def headers() -> dict[str, str]:
    return {"Origin": central, "Idempotency-Key": str(uuid4())}


def test_public_request_uses_the_central_host_and_cannot_activate_a_store() -> None:
    data = proposal()
    intent = headers()
    with TestClient(app, base_url=central) as client:
        assert client.get("/api/seller-intake").json() == {"suffix": "localhost"}
        for origin in ("https://aurora.localhost", "https://central.localhost.evil"):
            assert (
                client.post(path, json=data, headers=intent | {"Origin": origin}).status_code == 403
            )
        assert client.post(path, json=data, headers={"Origin": central}).status_code == 422
        for host in (
            "aurora.localhost",
            "suspensa.localhost",
            "central.other",
            "unknown.localhost",
        ):
            response = client.post(
                path, json=data, headers=intent | {"Host": host, "Origin": "https://" + host}
            )
            assert response.status_code == 404
        for invalid in (
            {"active": True},
            {"role": "owner"},
            {"host": "mare.localhost"},
            {"contact": "no-at"},
            {"label": "admin"},
            {"name": "  "},
        ):
            rejected = client.post(path, json={**data, **invalid}, headers=intent)
            assert rejected.status_code == 422
            assert data["contact"] not in rejected.text
            assert "application/problem+json" in rejected.headers["content-type"]
        saved = client.post(path, json=data, headers=intent)
        assert saved.status_code == 201
        assert set(saved.json()) == {"protocol", "address", "status"}
        assert saved.json()["address"] == "uniao-vale.localhost"
        assert saved.json()["status"] == "pending"
        UUID(saved.json()["protocol"])
        assert (
            client.get("/api/storefront", headers={"Host": "uniao-vale.localhost"}).status_code
            == 404
        )
        assert client.get(path).status_code == 405
        replay = client.post(
            path, json=data | {"label": "uniao-vale", "name": "União do Vale"}, headers=intent
        )
        assert replay.json() == saved.json()
        conflict = client.post(path, json=data | {"name": "Outra"}, headers=intent)
        assert conflict.status_code == 409
        assert conflict.json()["code"] == "key_conflict"
    with schema.begin() as db:
        assert (
            db.scalar(
                text("SELECT count(*) FROM seller_applications WHERE operation=:key"),
                {"key": UUID(intent["Idempotency-Key"])},
            )
            == 1
        )
    with engine.begin() as db, pytest.raises(DBAPIError) as denied:
        db.execute(text("SELECT * FROM seller_applications"))
    assert getattr(denied.value.orig, "sqlstate", None) == "42501"


def test_racing_applications_share_one_protocol_without_reserving_a_host() -> None:
    barrier = Barrier(2, timeout=10)
    data = proposal()
    intent = headers()

    def submit() -> str:
        with TestClient(app, base_url=central) as client:
            barrier.wait()
            result = client.post(path, json=data, headers=intent)
            assert result.status_code == 201
            return str(result.json()["protocol"])

    with ThreadPoolExecutor(max_workers=2) as pool:
        one, two = pool.submit(submit), pool.submit(submit)
        assert one.result() == two.result()
    with TestClient(app, base_url=central) as client:
        for label in ("aurora", "suspensa"):
            occupied = client.post(path, json=data | {"label": label}, headers=headers())
            assert occupied.status_code == 409
            assert occupied.json()["code"] == "address_unavailable"
        for label in ("uniao-sul", "uniao-norte"):
            assert (
                client.post(path, json=data | {"label": label}, headers=headers()).status_code
                == 201
            )
        limited = client.post(path, json=data | {"label": "uniao-leste"}, headers=headers())
        assert limited.status_code == 429
        assert client.post(path, json=data, headers=intent).json()["protocol"] == one.result()
