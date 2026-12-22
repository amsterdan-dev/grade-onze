from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from hashlib import sha256
from secrets import token_urlsafe
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from marketplace.bootstrap.api import app, engine, postgres
from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.owner_invites import InviteUnavailable
from marketplace.modules.platform.application.review import Reviews
from marketplace.modules.platform.application.sellers import Sellers
from marketplace.modules.platform.application.stores import AccessDenied
from marketplace.modules.platform.application.team_access import (
    AccessConflict,
    TeamAccess,
    Unavailable,
)
from marketplace.modules.platform.application.team_invites import TeamTarget
from marketplace.modules.platform.application.team_keys import Key, Member, Trial
from marketplace.modules.platform.domain.team_access import Access, Action, Preview
from marketplace.modules.platform.infrastructure.enrollment import PendingTeam
from marketplace.modules.platform.infrastructure.owner_invites import OwnerInvites
from marketplace.modules.platform.infrastructure.recovery import RecoveryJournal
from marketplace.modules.platform.infrastructure.review import ReviewTransactions
from marketplace.modules.platform.infrastructure.sellers import SellerApplications
from marketplace.modules.platform.infrastructure.team_access import TeamAccessJournal
from marketplace.modules.platform.infrastructure.team_invites import TeamInvites
from marketplace.modules.platform.infrastructure.team_keys import TeamKeyJournal

pytestmark = pytest.mark.integration
host = "nascente.localhost"
origin = "https://" + host
principal = "dona@example.test"
recipient = "nova@example.test"
session = "/api/session"
reviewer = database("grade_review", "REVIEW_PASSWORD")
schema = database("grade_schema", "MIGRATION_PASSWORD")
operators = TeamAccess(TeamAccessJournal(reviewer), frozenset([host, "mare.localhost"]))


class Mail:
    code: str

    def send(self, address: str, protocol: UUID, code: str) -> None:
        self.code = code


def prepare(owner_password: str, member_password: str) -> UUID:
    central = "central.localhost"
    inbox = Mail()
    sellers = Sellers(central, SellerApplications(engine).transaction, inbox)
    protocol = sellers.apply(central, uuid4(), "Nascente", "nascente", principal).protocol
    sellers.request_code(central, protocol)
    sellers.confirm_contact(central, protocol, inbox.code)
    reviews = Reviews(ReviewTransactions(reviewer).transaction, frozenset([host]))
    reviews.submit(reviews.inspect(protocol), host, "FIC-108000", "aprovar")
    with TestClient(app, base_url=origin) as client:
        for role, password in [("owner", owner_password), ("team", member_password)]:
            code = token_urlsafe(32)
            proof = sha256(code.encode()).digest()
            if role == "owner":
                OwnerInvites(reviewer).issue(protocol, host, proof)
            else:
                TeamInvites(reviewer).issue(TeamTarget(protocol, host, recipient), proof)
            response = client.post(
                f"/api/{role}-enrollments",
                headers={"Origin": origin},
                json={"code": code, "password": password},
            )
            assert response.status_code == 204
    return protocol


def login(client: TestClient, email: str, password: str) -> int:
    return client.post(
        session, json={"email": email, "password": password}, headers={"Origin": origin}
    ).status_code


def change(before: Preview, action: Action, number: int) -> None:
    operators.apply(
        before, action, f"FIC-{number:06d}", f"{action.value} {before.host} {before.recipient}"
    )


def contend(before: Preview) -> None:
    gate = Barrier(2, timeout=15)

    def promote(number: int) -> bool:
        gate.wait()
        try:
            change(before, Action.EDIT, number)
        except AccessConflict:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(promote, [1, 2])) == [False, True]


def challenge_headers(client: TestClient) -> dict[str, str]:
    return {"Origin": origin, "X-CSRF-Token": client.get(session).json()["csrf"]}


def check_owner_challenge(owner: TestClient, member: TestClient, password: str) -> None:
    path = "/api/team-challenges"
    roster = "/api/team-roster"
    body = {"password": password}
    headers = challenge_headers(owner)
    assert owner.get("/api/team-access").json() == {"owner": True}
    assert member.get("/api/team-access").json() == {"owner": False}
    assert member.post(path, headers=challenge_headers(member), json=body).status_code == 403
    assert (
        owner.post(
            path, headers=headers | {"Origin": "https://mare.localhost"}, json=body
        ).status_code
        == 403
    )
    assert (
        owner.post(path, headers=headers | {"X-CSRF-Token": "wrong"}, json=body).status_code == 403
    )
    assert (
        owner.post(path, headers=headers, json={"password": token_urlsafe(24)}).status_code == 403
    )

    def begin() -> dict[str, object]:
        response = owner.post(path, headers=headers, json=body)
        assert response.status_code == 200
        assert "no-store" in response.headers["Cache-Control"]
        assert all(item not in response.text for item in [password, recipient, principal])
        result = response.json()
        assert result["mode"] == "register"
        assert result["options"]["rp"]["id"] == host
        assert result["options"]["authenticatorSelection"]["userVerification"] == "required"
        return {"id": result["id"], "credential": {}}

    def pending(trial: dict[str, object]) -> bool:
        with schema.begin() as db:
            db.execute(
                text("""SELECT set_config('app.store_id',store_id::text,true)
                FROM store_hosts WHERE host=:host"""),
                {"host": host},
            )
            return (
                db.scalar(
                    text("SELECT challenge IS NOT NULL FROM team_key_trials WHERE trial_id=:id"),
                    {"id": trial["id"]},
                )
                is True
            )

    first, second = begin(), begin()
    assert not pending(first)
    assert pending(second)
    with TestClient(app, base_url=origin) as other:
        assert login(other, principal, password) == 200
        assert other.post(roster, headers=challenge_headers(other), json=second).status_code == 403
        assert pending(second)
    assert owner.post(roster, headers=headers, json=second).status_code == 403
    assert not pending(second)
    assert owner.post(roster, headers=headers, json=second).status_code == 403
    expired = begin()
    with schema.begin() as db:
        db.execute(
            text("""SELECT set_config('app.store_id',store_id::text,true)
                FROM store_hosts WHERE host=:host"""),
            {"host": host},
        )
        db.execute(
            text("""UPDATE team_key_trials SET expires_at=clock_timestamp()-interval '1 second'
                      WHERE trial_id=:id"""),
            {"id": expired["id"]},
        )
    assert owner.post(roster, headers=headers, json=expired).status_code == 403
    assert pending(begin())


def exercise_key_journal(client: TestClient) -> None:
    # Exercise storage independently from the browser verifier using inert bytes.
    journal = TeamKeyJournal(postgres)
    token = client.cookies["__Host-grade"]
    key = Key(b"sample-id", b"sample-material", 0)
    with journal.transaction(host) as store:
        owner = store.owner(store.session(token).actor)
        assert owner is not None
        assert owner.key is None
        with pytest.raises(AccessDenied):
            store.roster(owner)
        assert not store.register(owner, key)
        trial = Trial(uuid4(), bytes(64), True)
        store.issue(token, owner, trial)
        assert store.take(token, owner, trial.id) == trial
        assert store.register(owner, key)
        assert store.take(token, owner, trial.id) is None
        with pytest.raises(AccessDenied):
            store.roster(owner)
    for count, accepted in [(0, True), (2, True), (2, False), (1, False)]:
        with journal.transaction(host) as store:
            owner = store.owner(store.session(token).actor)
            assert owner is not None
            assert owner.key is not None
            assert owner.key.credential == key.credential
            trial = Trial(uuid4(), bytes(64), False)
            store.issue(token, owner, trial)
            assert store.take(token, owner, trial.id) == trial
            assert store.advance(owner, count) is accepted
            if accepted:
                assert store.roster(owner) == [Member(recipient, "viewer")]
            else:
                with pytest.raises(AccessDenied):
                    store.roster(owner)


def test_confirmed_decisions_invalidate_sessions_and_stale_authority() -> None:
    a, b = token_urlsafe(25), token_urlsafe(25)
    protocol = prepare(a, b)

    def inspect() -> Preview:
        return operators.inspect(protocol, host, principal, recipient)

    def reverse() -> Preview:
        return operators.inspect(protocol, host, recipient, principal)

    with pytest.raises(Unavailable):
        reverse()
    with pytest.raises(Unavailable):
        operators.inspect(protocol, "mare.localhost", principal, recipient)
    with pytest.raises(Unavailable):
        operators.inspect(protocol, host, principal, principal)
    original = inspect()
    assert original.access == Access.READER
    with pytest.raises(AccessConflict):
        change(replace(original, recipient="outra@example.test"), Action.EDIT, 1)
    with pytest.raises(AccessConflict):
        change(replace(original, owner_revision=1), Action.EDIT, 1)
    with pytest.raises(AccessConflict):
        change(replace(original, host="mare.localhost"), Action.EDIT, 1)
    with pytest.raises(AccessConflict):
        change(replace(original, protocol=uuid4()), Action.EDIT, 1)
    with schema.begin() as db:
        db.execute(
            text("""UPDATE store_hosts SET active=false,suspension_reason='security'
            WHERE host=:host"""),
            {"host": host},
        )
        db.execute(
            text("""UPDATE store_hosts SET active=true,suspension_reason=NULL
            WHERE host=:host"""),
            {"host": host},
        )
    with pytest.raises(AccessConflict):
        change(original, Action.EDIT, 1)
    with TestClient(app, base_url=origin) as owner, TestClient(app, base_url=origin) as member:
        assert login(owner, principal, a) == 200
        assert login(member, recipient, b) == 200
        assert member.get("/api/store").status_code == 403
        initial = inspect()
        contend(initial)
        assert owner.get(session).status_code == 200
        assert member.get(session).status_code == 401
        assert login(member, recipient, b) == 200
        assert member.get(session).json()["role"] == "editor"
        assert member.get("/api/store").status_code == 200
        change(inspect(), Action.READ, 3)
        assert member.get(session).status_code == 401
        assert login(member, recipient, b) == 200
        assert member.get("/api/store").status_code == 403
        assert operators.receipt(protocol, host, recipient, "FIC-000003") == Access.READER
        assert operators.receipt(protocol, host, principal, "FIC-000003") is None
        assert operators.receipt(protocol, "mare.localhost", recipient, "FIC-000003") is None
        with pytest.raises(AccessConflict):
            change(initial, Action.EDIT, 4)
        with pytest.raises(AccessConflict):
            change(inspect(), Action.EDIT, 3)
        assert member.get(session).status_code == 200
        pending = sha256(token_urlsafe(32).encode()).digest()
        TeamInvites(reviewer).issue(TeamTarget(protocol, host, "fila@example.test"), pending)
        assert PendingTeam(engine).candidate(host, pending)
        before = inspect()
        recoveries = RecoveryJournal(engine)
        proofs = [sha256(token_urlsafe(32).encode()).digest() for _ in range(2)]
        for email, proof in zip([principal, recipient], proofs, strict=True):
            assert recoveries.issue(host, email, proof)
            assert recoveries.candidate(host, proof)
        check_owner_challenge(owner, member, a)
        exercise_key_journal(owner)
        assert (
            owner.post(
                "/api/team-challenges", headers=challenge_headers(owner), json={"password": a}
            ).json()["mode"]
            == "verify"
        )
        change(before, Action.TRANSFER, 4)
        for proof in proofs:
            assert not recoveries.candidate(host, proof)
        assert not PendingTeam(engine).candidate(host, pending)
        assert member.get(session).status_code == 401
        assert owner.get(session).status_code == 401
        with pytest.raises(Unavailable):
            inspect()
        change(reverse(), Action.TRANSFER, 5)
        with pytest.raises(AccessConflict):
            change(before, Action.TRANSFER, 6)
        change(inspect(), Action.EDIT, 6)
        assert login(member, recipient, b) == 200
        change(inspect(), Action.TRANSFER, 7)
        assert member.get(session).status_code == 401
        assert login(member, recipient, b) == 200
        assert member.get("/api/store").status_code == 403
        assert login(owner, principal, a) == 200
        change(reverse(), Action.REMOVE, 8)
        assert owner.get(session).status_code == 401
        assert login(owner, principal, a) == 401
        assert member.get(session).status_code == 200
        with pytest.raises(Unavailable):
            reverse()
        with pytest.raises(InviteUnavailable):
            TeamInvites(reviewer).issue(TeamTarget(protocol, host, principal), pending)
        assert operators.receipt(protocol, host, principal, "FIC-000008") == Access.INACTIVE

    with schema.begin() as db:
        assert db.scalar(text("SELECT count(*) FROM team_key_trials")) == 0
        assert db.scalar(text("SELECT count(*) FROM team_changes")) == 0
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(UUID(int=1))})
        assert db.scalar(text("SELECT count(*) FROM team_changes")) == 0
        db.execute(
            text(
                """SELECT set_config('app.store_id',store_id::text,true)
                   FROM store_hosts WHERE host=:host"""
            ),
            {"host": host},
        )
        assert db.scalar(text("SELECT count(*) FROM team_key_trials")) == 0
        assert (
            db.scalar(text("SELECT count(*) FROM team_changes WHERE operator='grade_review'")) == 7
        )
        assert (
            db.scalar(text("SELECT count(*) FROM members WHERE NOT active AND NOT can_edit")) == 1
        )
    with TestClient(app, base_url=origin) as current:
        assert login(current, recipient, b) == 200
        assert (
            current.post(
                "/api/team-challenges", headers=challenge_headers(current), json={"password": b}
            ).status_code
            == 200
        )
