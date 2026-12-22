import re
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from hashlib import sha256
from secrets import token_urlsafe
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from marketplace.bootstrap.api import app, engine
from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.review import Reviews
from marketplace.modules.platform.application.sellers import Sellers
from marketplace.modules.platform.infrastructure.mail import LocalInbox
from marketplace.modules.platform.infrastructure.owner_invites import OwnerInvites
from marketplace.modules.platform.infrastructure.recovery import RecoveryJournal
from marketplace.modules.platform.infrastructure.review import ReviewTransactions
from marketplace.modules.platform.infrastructure.sellers import SellerApplications

pytestmark = pytest.mark.integration
schema = database("grade_schema", "MIGRATION_PASSWORD")
reviewer = database("grade_review", "REVIEW_PASSWORD")
host = "serra-alta.localhost"
origin = "https://" + host
headers = {"Origin": origin}
address = "recuperar@example.test"
request_path = "/api/password-recovery-requests"
reset_path = "/api/password-resets"
session = "/api/session"


class Mail:
    code: str

    def send(self, recipient: str, protocol: UUID, code: str) -> None:
        self.code = code


def prepare(password: str) -> UUID:
    central = "central.localhost"
    inbox = Mail()
    sellers = Sellers(central, SellerApplications(engine).transaction, inbox)
    protocol = sellers.apply(central, uuid4(), "Serra Alta", "serra-alta", address).protocol
    sellers.request_code(central, protocol)
    sellers.confirm_contact(central, protocol, inbox.code)
    desk = Reviews(ReviewTransactions(reviewer).transaction, frozenset([host]))
    sid = desk.submit(desk.inspect(protocol), host, "FIC-100023", "aprovar").store_id
    assert sid
    code = token_urlsafe(32)
    OwnerInvites(reviewer).issue(protocol, host, sha256(code.encode()).digest())
    with TestClient(app, base_url=origin) as client:
        assert request(client, address) == {"status": "accepted"}
        body = {"code": code, "password": password}
        assert client.post(reset_path, headers=headers, json=body).status_code == 422
        assert client.post("/api/owner-enrollments", headers=headers, json=body).status_code == 204
    return sid


def request(client: TestClient, email: str) -> dict[str, str]:
    result = client.post(request_path, headers=headers, json={"email": email})
    assert result.status_code == 202
    assert "no-store" in result.headers["cache-control"]
    assert "set-cookie" not in result.headers
    response: dict[str, str] = result.json()
    return response


def operate(sid: UUID, statement: str) -> None:
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:sid,true)"), {"sid": str(sid)})
        db.execute(text(statement), {"sid": sid})


def age(sid: UUID, minutes: int) -> None:
    operate(
        sid,
        f"""UPDATE password_recoveries SET issued_at=issued_at-interval '{minutes} minutes',
             expires_at=expires_at-interval '{minutes} minutes'""",
    )


def login(client: TestClient, password: str) -> int:
    return client.post(
        session, headers=headers, json={"email": address, "password": password}
    ).status_code


def code_from(letter: EmailMessage) -> str:
    assert letter["To"] == address
    assert host in letter["Subject"]
    body = letter.get_content()
    assert "http" not in body
    match = re.search(r"(?m)^([a-zA-Z0-9_-]{43})$", body)
    assert match
    return match.group(1)


def test_recover_verified_account_once_and_revoke_every_previous_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    messages: list[EmailMessage] = []
    monkeypatch.setattr(LocalInbox, "_deliver", staticmethod(messages.append))
    old = token_urlsafe(24)
    sid = prepare(old)
    assert not messages
    with TestClient(app, base_url=origin) as one, TestClient(app, base_url=origin) as two:
        assert login(one, old) == 200
        assert login(two, old) == 200
        expected = {"status": "accepted"}
        assert request(one, "unknown@example.test") == expected
        assert request(one, "real@example.org") == expected
        assert not messages
        assert one.post(request_path, json={"email": address}).status_code == 403
        assert request(one, address.upper()) == expected
        assert request(one, address) == expected
        assert len(messages) == 1
        first = code_from(messages[0])
        body = {"code": first, "password": token_urlsafe(32)}
        assert one.post(reset_path, json=body).status_code == 403
        assert (
            one.post(reset_path, json=body | {"email": address}, headers=headers).status_code == 422
        )
        assert one.post("/api/team-enrollments", json=body, headers=headers).status_code == 422
        other = "https://mare.localhost"
        denied = one.post(other + reset_path, headers={"Origin": other}, json=body)
        assert denied.status_code == 422
        assert denied.json()["code"] == "invalid_recovery"
        assert first not in denied.text
        assert body["password"] not in denied.text
        assert one.get(session).status_code == 200
        age(sid, 16)
        assert one.post(reset_path, headers=headers, json=body).status_code == 422
        assert request(one, address) == expected
        earlier = code_from(messages[-1])
        age(sid, 2)
        assert request(one, address) == expected
        fresh = code_from(messages[-1])
        assert earlier != fresh
        assert (
            one.post(reset_path, headers=headers, json=body | {"code": earlier}).status_code == 422
        )
        assert one.get(session).status_code == 200
        b = Barrier(2, timeout=15)
        values = [token_urlsafe(24), token_urlsafe(24)]

        def reset(value: str) -> int:
            with TestClient(app, base_url=origin) as client:
                b.wait()
                r = client.post(
                    reset_path, headers=headers, json={"code": fresh, "password": value}
                )
                assert "set-cookie" not in r.headers
                assert "no-store" in r.headers["cache-control"]
                assert value not in r.text
                assert fresh not in r.text
                return r.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(reset, values))
        assert sorted(results) == [204, 422]
        assert one.get(session).status_code == 401
        assert two.get(session).status_code == 401
        assert login(one, old) == 401
        assert login(one, values[results.index(422)]) == 401
        assert login(one, values[results.index(204)]) == 200
        assert one.get(session).json()["role"] == "viewer"
        assert one.post(reset_path, headers=headers, json=body | {"code": fresh}).status_code == 422
        assert len(messages) == 4
        assert "Senha alterada" in messages[-1]["Subject"]
        for secret in [*values, old, fresh]:
            assert secret not in messages[-1].get_content()
        verify_lifecycle(one, sid)


def verify_lifecycle(client: TestClient, sid: UUID) -> None:
    repo = RecoveryJournal(engine)

    def start() -> bytes:
        proof = sha256(token_urlsafe(32).encode()).digest()
        assert repo.issue(host, address, proof) is not None
        return proof

    age(sid, 16)
    stale = start()
    operate(sid, "UPDATE members SET active=false")
    assert repo.issue(host, address, stale) is None
    operate(sid, "UPDATE members SET active=true")
    assert not repo.candidate(host, stale)
    age(sid, 2)
    stale = start()
    operate(
        sid, "UPDATE store_hosts SET active=false,suspension_reason='security' WHERE store_id=:sid"
    )
    assert client.post(request_path, json={"email": address}, headers=headers).status_code == 404
    operate(sid, "UPDATE store_hosts SET active=true,suspension_reason=NULL WHERE store_id=:sid")
    assert not repo.candidate(host, stale)
    age(sid, 2)
    proof = sha256(token_urlsafe(32).encode()).digest()
    delivery = repo.issue(host, address, proof)
    assert delivery
    age(sid, 2)
    assert repo.issue(host, address, proof) is None
    age(sid, 16)
    newest = start()
    repo.revoke(host, delivery.delivery)
    assert repo.candidate(host, newest)
    with schema.begin() as db:
        assert db.scalar(text("SELECT count(*) FROM password_recoveries")) == 0
        db.execute(text("SELECT set_config('app.store_id',:sid,true)"), {"sid": str(sid)})
        assert (
            db.scalar(text("SELECT count(*) FROM password_recoveries WHERE reason='consumed'")) == 1
        )
        assert (
            db.scalar(
                text("""SELECT count(*) FROM password_recoveries
                              WHERE reason='membership_changed'""")
            )
            == 1
        )
        assert (
            db.scalar(text("SELECT count(*) FROM password_recoveries WHERE reason='suspended'"))
            == 1
        )
