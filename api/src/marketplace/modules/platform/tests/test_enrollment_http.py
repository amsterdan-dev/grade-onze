from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from secrets import token_urlsafe
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from marketplace.bootstrap.api import app, engine
from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.owner_invites import InviteUnavailable
from marketplace.modules.platform.application.review import Reviews
from marketplace.modules.platform.application.sellers import Sellers
from marketplace.modules.platform.infrastructure.enrollment import PendingOwners
from marketplace.modules.platform.infrastructure.owner_invites import OwnerInvites
from marketplace.modules.platform.infrastructure.review import ReviewTransactions
from marketplace.modules.platform.infrastructure.sellers import SellerApplications

pytestmark = pytest.mark.integration
schema = database("grade_schema", "MIGRATION_PASSWORD")
reviewer = database("grade_review", "REVIEW_PASSWORD")
path = "/api/owner-enrollments"
host = "clube-barra.localhost"
origin = "https://" + host
email = "barra@example.test"
headers = {"Origin": origin}


class Inbox:
    code: str

    def send(self, recipient: str, protocol: UUID, code: str) -> None:
        self.code = code


def approve() -> tuple[UUID, UUID]:
    central = "central.localhost"
    inbox = Inbox()
    sellers = Sellers(central, SellerApplications(engine).transaction, inbox)
    receipt = sellers.apply(central, uuid4(), "Clube da Barra", "clube-barra", email)
    sellers.request_code(central, receipt.protocol)
    sellers.confirm_contact(central, receipt.protocol, inbox.code)
    desk = Reviews(ReviewTransactions(reviewer).transaction, frozenset([host]))
    sid = desk.submit(desk.inspect(receipt.protocol), host, "FIC-808080", "aprovar").store_id
    assert sid is not None
    return sid, receipt.protocol


def age(sid: UUID) -> None:
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(sid)})
        db.execute(
            text("""UPDATE owner_invites SET issued_at=issued_at-interval '31 minutes',
                           expires_at=expires_at-interval '31 minutes'""")
        )


def test_only_one_holder_can_enroll_and_only_as_viewer() -> None:
    sid, protocol = approve()
    invitations = OwnerInvites(reviewer)
    password = token_urlsafe(30)
    code = token_urlsafe(32)
    proof = sha256(code.encode()).digest()
    invitations.issue(protocol, host, proof)
    body = {"code": code, "password": password}
    with TestClient(app, base_url=origin) as client:
        assert client.post(path, json=body).status_code == 403
        assert (
            client.post(path, headers={"Origin": "https://mare.localhost"}, json=body).status_code
            == 403
        )
        for field in ({"host": host}, {"password": "tiny"}, {"code": code[:-1]}):
            response = client.post(path, headers=headers, json=body | field)
            assert response.status_code == 422
            assert "no-store" in response.headers["cache-control"]
            assert password not in response.text
            assert code not in response.text
        for other, status in [("mare.localhost", 422), ("central.localhost", 404)]:
            url = "https://" + other
            result = client.post(url + path, headers={"Origin": url}, json=body)
            assert result.status_code == status
        age(sid)
        expired = client.post(path, headers=headers, json=body)
        assert expired.json()["code"] == "invalid_invite"
        assert expired.status_code == 422
        code = token_urlsafe(32)
        invitations.issue(protocol, host, sha256(code.encode()).digest())
        assert invitations.revoke(protocol, host, None)
        refused = client.post(path, headers=headers, json=body | {"code": code})
        assert refused.json()["code"] == "invalid_invite"
        assert refused.status_code == 422

    age(sid)
    code = token_urlsafe(32)
    proof = sha256(code.encode()).digest()
    invitations.issue(protocol, host, proof)
    assert PendingOwners(engine).candidate(host, proof)
    barrier = Barrier(2, timeout=15)
    passwords = [token_urlsafe(32), token_urlsafe(32)]

    def accept(value: str) -> int:
        with TestClient(app, base_url=origin) as client:
            barrier.wait()
            result = client.post(path, headers=headers, json={"code": code, "password": value})
            assert "set-cookie" not in result.headers
            assert code not in result.text
            assert value not in result.text
            return result.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(accept, passwords))
    assert sorted(results) == [204, 422]
    assert accept_again(code, password) == 422
    with pytest.raises(InviteUnavailable):
        invitations.issue(protocol, host, proof)

    with TestClient(app, base_url=origin) as client:
        assert client.get("/api/session").status_code == 401
        for expected, status in [(422, 401), (204, 200)]:
            result = client.post(
                "/api/session",
                headers=headers,
                json={"email": email, "password": passwords[results.index(expected)]},
            )
            assert result.status_code == status
        assert client.get("/api/session").json()["role"] == "viewer"
        assert client.get("/api/store").status_code == 403

    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(sid)})
        row = db.execute(
            text("""SELECT active,can_edit,access_revision,
                          starts_with(password_hash,'$argon2id$') AS hashed FROM members""")
        ).one()
        assert row.active
        assert not row.can_edit
        assert row.hashed
        assert row.access_revision == 2
        assert db.scalar(text("SELECT count(*) FROM owner_invites WHERE reason='accepted'")) == 1
        assert db.scalar(text("SELECT count(*) FROM owner_invites WHERE proof IS NOT NULL")) == 0


def accept_again(code: str, password: str) -> int:
    with TestClient(app, base_url=origin) as client:
        return client.post(
            path, headers=headers, json={"code": code, "password": password}
        ).status_code
