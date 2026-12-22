from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from secrets import token_urlsafe
from threading import Barrier
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from marketplace.bootstrap.api import app, engine, postgres
from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.stores import AccessDenied
from marketplace.modules.platform.application.team_access import TeamAccess
from marketplace.modules.platform.application.team_keys import (
    Context,
    Intent,
    Key,
    Owner,
    TeamKeys,
    Trial,
)
from marketplace.modules.platform.domain.team_access import Access, Action
from marketplace.modules.platform.infrastructure.team_access import TeamAccessJournal
from marketplace.modules.platform.infrastructure.team_keys import TeamKeyJournal
from marketplace.modules.platform.tests.team_fixture import prepare_team

pytestmark = pytest.mark.integration
host = "centelha.localhost"
origin = "https://" + host
principal = "centelha@example.test"
recipient = "ala@example.test"
reserve = "suplente@example.test"
reviewer = database("grade_review", "REVIEW_PASSWORD")
schema = database("grade_schema", "MIGRATION_PASSWORD")
journal = TeamKeyJournal(postgres)


class Device:
    """Isolate the journal from the browser. The E2E uses a WebAuthn authenticator."""

    def options(self, host: str, owner: Owner, trial: Trial) -> dict[str, object]:
        return {}

    def verify(
        self, context: Context, owner: Owner, trial: Trial, credential: dict[str, object]
    ) -> Key:
        return Key(b"test-device", b"test-public-key", 0)


service = TeamKeys(journal.transaction, Device(), journal.write)


def login(client: TestClient, email: str, password: str) -> Context:
    response = client.post(
        "/api/session", json={"email": email, "password": password}, headers={"Origin": origin}
    )
    assert response.status_code == 200
    return Context(host, origin, client.cookies["__Host-grade"], response.json()["csrf"])


def choose(context: Context, password: str, action: Action = Action.EDIT) -> Intent:
    trial, _ = service.begin(context, password)
    members = service.complete(context, trial.id, {})
    assert members is not None
    assert len(members) == 1
    assert members[0].email == recipient
    return Intent(members[0].preview, host, recipient, action)


def expire(ticket: UUID) -> None:
    with schema.begin() as db:
        db.execute(
            text("""SELECT set_config('app.store_id',store_id::text,true)
                   FROM store_hosts WHERE host=:host"""),
            {"host": host},
        )
        assert (
            db.execute(
                text("""UPDATE team_previews SET expires_at=clock_timestamp()
                    WHERE ticket=:ticket"""),
                {"ticket": ticket},
            ).rowcount
            == 1
        )


def remove_only_the_confirmed_member(context: Context, password: str, other: str) -> str:
    with TestClient(app, base_url=origin) as guest:
        login(guest, reserve, other)
        trial, _ = service.begin(context, password)
        roster = service.complete(context, trial.id, {})
        assert roster is not None
        assert {member.email for member in roster} == {recipient, reserve}
        target = next(member for member in roster if member.email == reserve)
        intent = Intent(target.preview, host, reserve, Action.REMOVE)
        with pytest.raises(AccessDenied):
            service.begin_change(context, password, replace(intent, recipient=recipient))
        trial, _ = service.begin_change(context, password, intent)
        reference = service.complete_change(context, trial.id, {}, intent)
        assert guest.get("/api/session").status_code == 401
        with pytest.raises(AccessDenied):
            service.complete_change(context, trial.id, {}, intent)
        return reference


def prove_scope(first: Context, second: Context, password: str) -> None:
    intent = choose(first, password)
    with pytest.raises(AccessDenied):
        service.begin_change(second, password, intent)
    expire(intent.preview)
    with pytest.raises(AccessDenied):
        service.begin_change(first, password, intent)
    intent = choose(first, password)
    change, _ = service.begin_change(first, password, intent)
    with pytest.raises(AccessDenied):
        service.begin_change(first, password, intent)
    with pytest.raises(AccessDenied):
        service.complete_change(first, change.id, {}, replace(intent, action=Action.TRANSFER))
    with pytest.raises(AccessDenied):
        service.complete_change(first, change.id, {}, intent)
    assert choose(first, password).preview != intent.preview


def contend(first: Context, second: Context, password: str) -> str:
    gate = Barrier(2, timeout=15)

    def promote(context: Context) -> str | None:
        intent = choose(context, password)
        trial, _ = service.begin_change(context, password, intent)
        gate.wait()
        try:
            return service.complete_change(context, trial.id, {}, intent)
        except AccessDenied:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(promote, [first, second]))
    assert results.count(None) == 1
    return next(result for result in results if result is not None)


def test_confirmed_panel_decision_revokes_the_old_session_and_preserves_one_receipt() -> None:
    password, other = token_urlsafe(25), token_urlsafe(25)
    protocol = prepare_team(
        reviewer, host, principal, recipient, password, other, "FIC-108211", extra_member=reserve
    )
    operators = TeamAccess(TeamAccessJournal(reviewer), frozenset([host]))
    with (
        TestClient(app, base_url=origin) as owner,
        TestClient(app, base_url=origin) as tab,
        TestClient(app, base_url=origin) as member,
    ):
        first = login(owner, principal, password)
        second = login(tab, principal, password)
        person = login(member, recipient, other)
        registration, _ = service.begin(first, password)
        assert service.complete(first, registration.id, {}) is None
        removed = remove_only_the_confirmed_member(first, password, other)
        assert operators.receipt(protocol, host, reserve, removed) == Access.INACTIVE
        assert member.get("/api/session").status_code == 200
        prove_scope(first, second, password)
        preview = choose(first, password)
        with pytest.raises(AccessDenied):
            service.begin_change(person, other, preview)
        with TestClient(app, base_url=origin) as third:
            previous = login(third, principal, password)
            removal = choose(previous, password, Action.REMOVE)
            stale, _ = service.begin_change(previous, password, removal)
            receipt = contend(first, second, password)
            # Removal is still a valid action for an editor. Only the revision is stale.
            with pytest.raises(AccessDenied):
                service.complete_change(previous, stale.id, {}, removal)
        assert operators.receipt(protocol, host, recipient, receipt) == Access.EDITOR
        assert member.get("/api/session").status_code == 401
        login(member, recipient, other)
        assert member.get("/api/store").status_code == 200
        # Leave a real pending transfer to be revoked by the recovery procedure.
        intent = choose(first, password, Action.TRANSFER)
        pending, _ = service.begin_change(first, password, intent)
        with journal.transaction(host) as repo:
            actor = repo.owner(repo.session(first.token).actor)
            assert actor is not None
            assert repo.preview(actor, intent.preview) is None
        assert not pending.register


def test_panel_cannot_invoke_operator_or_internal_sql_or_read_previews_directly() -> None:
    with engine.begin() as db:
        assert db.scalar(text("SELECT current_user")) == "grade_app"
        for name in ["team_previews", "team_changes", "team_passkeys"]:
            assert not db.scalar(
                text(
                    "SELECT has_table_privilege(current_user,:name,'SELECT,INSERT,UPDATE,DELETE')"
                ),
                {"name": name},
            )
        for name in [
            "apply_team_change",
            "inspect_team",
            "issue_team_key_trial",
            "finish_team_key_trial",
        ]:
            assert (
                db.scalar(
                    text("""SELECT has_function_privilege(current_user,p.oid,'EXECUTE')
                FROM pg_proc p WHERE p.proname=:name"""),
                    {"name": name},
                )
                is False
            )
