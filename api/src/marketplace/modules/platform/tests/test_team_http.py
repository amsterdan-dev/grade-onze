from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from hashlib import sha256
from secrets import token_urlsafe
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from marketplace.bootstrap.api import app, engine
from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.owner_invites import InviteLimited, InviteUnavailable
from marketplace.modules.platform.application.review import Reviews
from marketplace.modules.platform.application.sellers import Sellers
from marketplace.modules.platform.application.team_invites import TeamTarget
from marketplace.modules.platform.infrastructure.enrollment import PendingTeam
from marketplace.modules.platform.infrastructure.owner_invites import OwnerInvites
from marketplace.modules.platform.infrastructure.review import ReviewTransactions
from marketplace.modules.platform.infrastructure.sellers import SellerApplications
from marketplace.modules.platform.infrastructure.team_invites import TeamInvites

pytestmark = pytest.mark.integration
schema = database("grade_schema", "MIGRATION_PASSWORD")
reviewer = database("grade_review", "REVIEW_PASSWORD")
team = TeamInvites(reviewer)
host = "clube-praia.localhost"
origin = "https://" + host
headers = {"Origin": origin}
path = "/api/team-enrollments"
owner_path = "/api/owner-enrollments"
owner_email = "praia@example.test"


class Inbox:
    code: str

    def send(self, recipient: str, protocol: UUID, code: str) -> None:
        self.code = code


def digest(code: str) -> bytes:
    return sha256(code.encode()).digest()


def approve() -> tuple[UUID, TeamTarget]:
    central = "central.localhost"
    inbox = Inbox()
    sellers = Sellers(central, SellerApplications(engine).transaction, inbox)
    receipt = sellers.apply(central, uuid4(), "Clube da Praia", "clube-praia", owner_email)
    sellers.request_code(central, receipt.protocol)
    sellers.confirm_contact(central, receipt.protocol, inbox.code)
    desk = Reviews(ReviewTransactions(reviewer).transaction, frozenset([host]))
    shop = desk.submit(desk.inspect(receipt.protocol), host, "FIC-313375", "aprovar").store_id
    assert shop
    target = TeamTarget(receipt.protocol, host, "equipe@example.test")
    code = token_urlsafe(32)
    OwnerInvites(reviewer).issue(target.protocol, host, digest(code))
    with pytest.raises(InviteUnavailable):
        team.issue(target, digest(token_urlsafe(32)))
    with TestClient(app, base_url=origin) as client:
        body = {"code": code, "password": token_urlsafe(24)}
        assert client.post(path, json=body, headers=headers).status_code == 422
        assert client.post(owner_path, json=body, headers=headers).status_code == 204
    return shop, target


def execute(shop: UUID, statement: str) -> None:
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(shop)})
        db.execute(text(statement), {"shop": shop})


def age(shop: UUID, minutes: int) -> None:
    execute(
        shop,
        f"""UPDATE team_invites SET issued_at=issued_at-interval '{minutes} minutes',
        expires_at=expires_at-interval '{minutes} minutes' WHERE proof IS NOT NULL""",
    )


def test_revocation_rotation_and_authority_are_scoped_to_the_target() -> None:
    shop, to = approve()
    for bad in (
        replace(to, email=owner_email),
        replace(to, protocol=uuid4()),
        replace(to, host="mare.localhost"),
    ):
        with pytest.raises(InviteUnavailable):
            team.issue(bad, digest(token_urlsafe(32)))
    pending = PendingTeam(engine)
    first = digest(token_urlsafe(32))
    old = team.issue(to, first)
    assert pending.candidate(host, first)
    assert not team.revoke(replace(to, email="outra@example.test"), None)
    with pytest.raises(InviteLimited):
        team.issue(to, digest(token_urlsafe(32)))
    age(shop, 2)
    second = digest(token_urlsafe(32))
    team.issue(to, second)
    assert not team.revoke(to, old)
    assert not pending.candidate(host, first)
    assert pending.candidate(host, second)
    assert team.revoke(to, None)
    assert not team.revoke(to, None)
    assert not pending.candidate(host, second)
    third = digest(token_urlsafe(32))
    team.issue(replace(to, email="prazo@example.test"), third)
    age(shop, 31)
    assert not pending.candidate(host, third)
    fourth = digest(token_urlsafe(32))
    team.issue(replace(to, email="mudanca@example.test"), fourth)
    assert pending.candidate(host, fourth)
    execute(shop, "UPDATE members SET active=false")
    execute(shop, "UPDATE members SET active=true")
    assert not pending.candidate(host, fourth)
    fifth = digest(token_urlsafe(32))
    team.issue(replace(to, email="suspensa@example.test"), fifth)
    execute(
        shop,
        "UPDATE store_hosts SET active=false,suspension_reason='security' WHERE store_id=:shop",
    )
    execute(shop, "UPDATE store_hosts SET active=true,suspension_reason=NULL WHERE store_id=:shop")
    assert not pending.candidate(host, fifth)
    accept_under_contention(shop, replace(to, email="leitora@example.test"))
    # Moving ownership away and back must not bring a previous invitation back.
    before_transfer = digest(token_urlsafe(32))
    team.issue(replace(to, email="transferencia@example.test"), before_transfer)
    assert pending.candidate(host, before_transfer)
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(shop)})
        for email in ("leitora@example.test", owner_email):
            db.execute(
                text("""UPDATE store_owners SET actor=(
                    SELECT actor FROM members WHERE email=:email)"""),
                {"email": email},
            )
    assert not pending.candidate(host, before_transfer)
    team.issue(replace(to, email="reserva@example.test"), digest(token_urlsafe(32)))


def accept_under_contention(shop: UUID, to: TeamTarget) -> None:
    code = token_urlsafe(32)
    team.issue(to, digest(code))
    body = {"code": code, "password": token_urlsafe(28)}
    with TestClient(app, base_url=origin) as client:
        assert client.post(owner_path, headers=headers, json=body).status_code == 422
        assert client.post(path, json=body).status_code == 403
        assert (
            client.post(path, json=body, headers={"Origin": "https://mare.localhost"}).status_code
            == 403
        )
        for field in ({"role": "owner"}, {"email": owner_email}, {"can_edit": True}):
            result = client.post(path, headers=headers, json=body | field)
            assert result.status_code == 422
            assert code not in result.text
            assert body["password"] not in result.text
        other = "https://mare.localhost"
        assert client.post(other + path, json=body, headers={"Origin": other}).status_code == 422

    barrier = Barrier(2, timeout=15)
    values = [token_urlsafe(25), token_urlsafe(25)]

    def accept(value: str) -> int:
        with TestClient(app, base_url=origin) as client:
            barrier.wait()
            result = client.post(path, headers=headers, json=body | {"password": value})
            assert "set-cookie" not in result.headers
            assert "no-store" in result.headers["cache-control"]
            return result.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(accept, values))
    assert sorted(results) == [204, 422]
    assert not team.revoke(to, None)
    with pytest.raises(InviteUnavailable):
        team.issue(to, digest(token_urlsafe(32)))
    with TestClient(app, base_url=origin) as client:
        assert client.post(path, headers=headers, json=body).status_code == 422
        for outcome, status in [(422, 401), (204, 200)]:
            credentials = {"email": to.email, "password": values[results.index(outcome)]}
            assert (
                client.post("/api/session", headers=headers, json=credentials).status_code == status
            )
        assert client.get("/api/session").json()["role"] == "viewer"
        assert client.get("/api/store").status_code == 403

    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(shop)})
        assert db.scalar(text("SELECT count(*) FROM members")) == 2
        assert (
            db.scalar(
                text("""SELECT email FROM store_owners
                       JOIN members USING(store_id,actor)""")
            )
            == owner_email
        )
        assert (
            db.scalar(
                text("""SELECT count(*) FROM team_invites WHERE reason='accepted'
                              AND member_id<>owner_id AND proof IS NULL""")
            )
            == 1
        )
        assert db.scalar(text("SELECT count(*) FROM team_invites WHERE reason='suspended'")) == 1
        assert (
            db.scalar(text("SELECT count(*) FROM team_invites WHERE reason='identity_changed'"))
            == 2
        )
