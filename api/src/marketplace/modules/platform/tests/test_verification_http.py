import hashlib
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from marketplace.bootstrap.api import app, engine
from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.sellers import DeliveryUnavailable
from marketplace.modules.platform.infrastructure.mail import LocalInbox

pytestmark = pytest.mark.integration
central = "https://central.localhost"
send = "/api/seller-verifications"
confirm = "/api/seller-confirmations"
origin = {"Origin": central}


def register(client: TestClient) -> str:
    response = client.post(
        "/api/seller-applications",
        json={"name": "Vale do Sol", "label": "vale-sol", "contact": f"{uuid4().hex}@example.test"},
        headers={**origin, "Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 201
    return str(response.json()["protocol"])


def test_public_proof_rejects_untrusted_context_and_invalid_code() -> None:
    with TestClient(app, base_url=central) as client:
        protocol = register(client)
        for endpoint, data in (
            (send, {"protocol": protocol}),
            (confirm, {"protocol": protocol, "code": "1" * 32}),
        ):
            assert (
                client.post(
                    endpoint, json=data, headers={"Origin": "https://mare.localhost"}
                ).status_code
                == 403
            )
            assert (
                client.post(
                    endpoint,
                    json=data,
                    headers={"Origin": "https://mare.localhost", "Host": "mare.localhost"},
                ).status_code
                == 404
            )
            assert (
                client.post(endpoint, json={**data, "active": True}, headers=origin).status_code
                == 422
            )
        for key in (protocol, str(uuid4())):
            rejected = client.post(
                confirm, json={"protocol": key, "code": "1" * 32}, headers=origin
            )
            assert rejected.status_code == 422
            assert rejected.json()["code"] == "invalid_confirmation"
            assert "1" * 32 not in rejected.text


schema = database("grade_schema", "MIGRATION_PASSWORD")


@pytest.fixture
def inbox(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    messages: list[str] = []

    def capture(_self: LocalInbox, recipient: str, protocol: UUID, code: str) -> None:
        assert recipient.endswith("@example.test")
        assert str(protocol) not in code
        messages.append(code)

    monkeypatch.setattr(LocalInbox, "send", capture)
    return messages


def test_delivery_is_limited_and_proof_is_consumed_once(inbox: list[str]) -> None:
    with TestClient(app, base_url=central) as client:
        protocol = register(client)
        other = register(client)
        payload = {"protocol": protocol}
        response = client.post(send, json=payload, headers=origin)
        assert response.status_code == 202
        assert response.json() == {"status": "sent"}
        assert "no-store" in response.headers["cache-control"]
        assert len(inbox) == 1
        assert client.post(send, json=payload, headers=origin).status_code == 429
        assert len(inbox) == 1
        assert (
            client.post(
                confirm, json={"protocol": other, "code": inbox[0]}, headers=origin
            ).status_code
            == 422
        )
        with schema.begin() as db:
            proof = db.scalar(
                text("SELECT proof FROM seller_codes WHERE protocol=:p"), {"p": UUID(protocol)}
            )
            assert proof == hashlib.sha256(inbox[0].encode()).digest()
        with engine.begin() as db, pytest.raises(DBAPIError) as denied:
            db.execute(text("SELECT * FROM seller_codes"))
        assert getattr(denied.value.orig, "sqlstate", None) == "42501"

        barrier = Barrier(2, timeout=10)

        def submit() -> int:
            with TestClient(app, base_url=central) as concurrent:
                barrier.wait()
                result = concurrent.post(
                    confirm, json={**payload, "code": inbox[0]}, headers=origin
                )
                if result.status_code == 200:
                    assert result.json() == {"status": "verified"}
                return result.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            one, two = pool.submit(submit), pool.submit(submit)
            assert sorted([one.result(), two.result()]) == [200, 422]
        assert client.post(send, json=payload, headers=origin).status_code == 409
        assert len(inbox) == 1
        with schema.begin() as db:
            assert (
                db.scalar(
                    text("""SELECT count(*) FROM seller_codes c
                JOIN seller_applications a USING(protocol)
                WHERE c.protocol=:p AND c.proof IS NULL AND c.verified_at IS NOT NULL
                AND a.status='pending'"""),
                    {"p": UUID(protocol)},
                )
                == 1
            )
            assert (
                db.scalar(text("SELECT count(*) FROM store_hosts WHERE host='vale-sol.localhost'"))
                == 0
            )


def shift(protocol: str, minutes: int) -> None:
    with schema.begin() as db:
        db.execute(
            text(
                "UPDATE seller_codes SET issued_at=issued_at-make_interval(mins=>:n) "
                "WHERE protocol=:p"
            ),
            {"n": minutes, "p": UUID(protocol)},
        )


def test_resend_expiration_attempts_and_contact_change(inbox: list[str]) -> None:
    with TestClient(app, base_url=central) as client:
        protocol = register(client)
        payload = {"protocol": protocol}

        def request_code() -> int:
            return client.post(send, json=payload, headers=origin).status_code

        def attempt(code: str) -> int:
            return client.post(confirm, json={**payload, "code": code}, headers=origin).status_code

        assert request_code() == 202
        shift(protocol, 2)
        assert request_code() == 202
        assert attempt(inbox[0]) == 422
        for _ in range(4):
            assert attempt("0" * 32) == 422
        assert attempt(inbox[1]) == 422
        shift(protocol, 2)
        assert request_code() == 202
        shift(protocol, 2)
        assert request_code() == 429
        shift(protocol, 16)
        assert attempt(inbox[2]) == 422
        assert request_code() == 202
        with schema.begin() as db:
            db.execute(
                text(
                    "UPDATE seller_applications SET contact='changed@example.test' "
                    "WHERE protocol=:p"
                ),
                {"p": UUID(protocol)},
            )
        assert attempt(inbox[3]) == 422
        assert request_code() == 202


def test_delivery_failure_does_not_leak_contact(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_self: LocalInbox, recipient: str, protocol: UUID, code: str) -> None:
        raise DeliveryUnavailable

    monkeypatch.setattr(LocalInbox, "send", fail)
    with TestClient(app, base_url=central) as client:
        payload = {"protocol": register(client)}
        response = client.post(send, json=payload, headers=origin)
        assert response.status_code == 503
        assert "example.test" not in response.text
        assert client.post(send, json=payload, headers=origin).status_code == 429
