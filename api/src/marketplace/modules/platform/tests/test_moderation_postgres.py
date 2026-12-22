import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from marketplace.bootstrap.api import app, engine
from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.moderation import Moderation
from marketplace.modules.platform.application.stores import AccessDenied, LoginRequired
from marketplace.modules.platform.application.team_keys import Context, Key, Owner, Trial
from marketplace.modules.platform.domain.moderation import Suspension, Target
from marketplace.modules.platform.domain.suspension import Reason
from marketplace.modules.platform.infrastructure.moderation import ModerationJournal
from marketplace.modules.platform.tests.test_stores_http import login

pytestmark = pytest.mark.integration
central = "central.localhost"
origin = "https://" + central
email = "operadora@example.test"
session = "/api/moderation-session"
challenge = "/api/moderation-challenges"
cookie = "__Host-grade-moderation"
schema = database("grade_schema", "MIGRATION_PASSWORD")


class Device:
    """Exercise the database boundary. Chromium verifies the real ceremony separately."""

    def options(self, host: str, owner: Owner, trial: Trial) -> dict[str, object]:
        return {}

    def verify(
        self, context: Context, owner: Owner, trial: Trial, credential: dict[str, object]
    ) -> Key:
        return Key(b"moderation-test", b"fixture-key", 0)


desk = ModerationJournal(engine)
service = Moderation(desk.transaction, Device())


def authenticate() -> Context:
    token, csrf = service.login(email, os.environ["MODERATOR_PASSWORD"], "")
    return Context(central, origin, token, csrf)


def test_only_local_functions_can_touch_the_moderators_and_receipts() -> None:
    with engine.connect() as db:
        for table in (
            "moderators",
            "moderation_scope",
            "moderation_sessions",
            "moderation_trials",
            "moderation_receipts",
        ):
            for role in ("grade_app", "grade_review", "grade_dispatch", "grade_worker"):
                assert not db.scalar(
                    text("SELECT has_table_privilege(:role,:table,'SELECT,INSERT,UPDATE,DELETE')"),
                    {"role": role, "table": table},
                )
        assert not db.scalar(
            text("""
            SELECT has_function_privilege('grade_app','moderation_queue(uuid)','EXECUTE')
        """)
        )
        assert not db.scalar(
            text("""
            SELECT has_function_privilege('grade_review','moderation_operator(text)','EXECUTE')
        """)
        )


def test_store_logins_and_cross_site_calls_cannot_open_moderation() -> None:
    credentials = {"email": email, "password": os.environ["MODERATOR_PASSWORD"]}
    store = "https://campo-sul.localhost"
    with TestClient(app, base_url=store) as client:
        headers = login(client, store)
        assert client.post(session, headers=headers, json=credentials).status_code == 404
        assert client.post(challenge, headers=headers, json={}).status_code == 404
    with TestClient(app, base_url=origin) as client:
        headers = {"Origin": origin}
        assert client.post(session, json=credentials, headers={"Origin": store}).status_code == 403
        failed = client.post(
            session, json={"email": email, "password": os.environ["DEMO_PASSWORD"]}, headers=headers
        )
        assert failed.status_code == 401
        response = client.post(session, json=credentials, headers=headers)
        assert response.status_code == 200
        assert "no-store" in response.headers["cache-control"]
        assert set(response.json()) == {"csrf"}
        assert cookie in client.cookies
        attributes = response.headers["set-cookie"].lower()
        assert "domain=" not in attributes
        assert all(
            part in attributes
            for part in ("secure", "httponly", "samesite=strict", "path=/", "max-age=900")
        )
        headers["X-CSRF-Token"] = response.json()["csrf"]
        attempt = client.post(challenge, headers={**headers, "X-CSRF-Token": "wrong"}, json={})
        assert attempt.status_code == 403
        assert client.post(challenge, headers=headers, json={}).status_code == 200
        prior = client.cookies[cookie]
        assert client.delete(session, headers=headers).status_code == 204
        assert cookie not in client.cookies
        client.cookies.set(cookie, prior)
        assert client.post(challenge, headers=headers, json={}).status_code == 401


def directory(context: Context) -> list[Target]:
    trial, _ = service.begin(context, None)
    shops = service.complete(context, trial.id, {}, None)
    assert shops is not None
    return shops


def reject_obsolete(context: Context, decision: Suspension) -> Suspension:
    trial, _ = service.begin(context, decision)
    with schema.begin() as db:
        db.execute(
            text("SELECT set_config('app.store_id',:id,true)"), {"id": str(decision.target.id)}
        )
        db.execute(
            text("UPDATE stores SET revision=revision+1 WHERE store_id=:id"),
            {"id": decision.target.id},
        )
    with pytest.raises(AccessDenied):
        service.complete(context, trial.id, {}, decision)
    with pytest.raises(AccessDenied):
        service.begin(context, decision)
    updated = replace(
        decision, target=replace(decision.target, revision=decision.target.revision + 1)
    )
    # Even guessing the new revision requires a fresh directory read.
    with pytest.raises(AccessDenied):
        service.begin(context, updated)
    assert updated.target in directory(context)
    trial, _ = service.begin(context, updated)
    # A suspended and reopened host still invalidates a previously signed decision.
    with schema.begin() as db:
        db.execute(
            text(
                "UPDATE store_hosts SET active=false,suspension_reason='security' "
                "WHERE store_id=:id"
            ),
            {"id": updated.target.id},
        )
        db.execute(
            text("UPDATE store_hosts SET active=true,suspension_reason=NULL WHERE store_id=:id"),
            {"id": updated.target.id},
        )
    with pytest.raises(AccessDenied):
        service.complete(context, trial.id, {}, updated)
    # A dialog opened before the cycle cannot issue a fresh challenge either.
    with pytest.raises(AccessDenied):
        service.begin(context, updated)
    assert updated.target in directory(context)
    return updated


def reject_tampering(context: Context, decision: Suspension) -> None:
    outside = Target(UUID(int=2), "mare.localhost", "Maré", 1)
    with pytest.raises(AccessDenied):
        service.begin(context, replace(decision, target=outside))
    trial, _ = service.begin(context, decision)
    with desk.transaction() as repo:
        operator, _ = repo.operator(context.token)
        pending = repo.take(context.token, operator, trial.id)
        assert pending is not None
        assert (
            repo.finish(
                context.token, operator, pending, 0, replace(decision, reason=Reason.SECURITY)
            )
            is None
        )
    with pytest.raises(AccessDenied):
        service.complete(context, trial.id, {}, decision)
    trial, _ = service.begin(context, decision)
    with schema.begin() as db:
        db.execute(
            text("UPDATE moderation_trials SET expires_at=clock_timestamp() WHERE trial_id=:id"),
            {"id": trial.id},
        )
    with pytest.raises(AccessDenied):
        service.complete(context, trial.id, {}, decision)


def revoke(context: Context, decision: Suspension) -> None:
    trial, _ = service.begin(context, decision)
    with schema.begin() as db:
        db.execute(
            text(
                "DELETE FROM moderation_scope WHERE store_id=:id "
                "AND actor=(SELECT actor FROM moderators WHERE email=:email)"
            ),
            {"id": decision.target.id, "email": email},
        )
    with pytest.raises(LoginRequired):
        service.complete(context, trial.id, {}, decision)
    with schema.begin() as db:
        db.execute(
            text(
                "INSERT INTO moderation_scope SELECT actor,:id FROM moderators WHERE email=:email"
            ),
            {"id": decision.target.id, "email": email},
        )


def contend(decision: Suspension, survivor: Target) -> None:
    barrier = Barrier(2)

    def confirm(context: Context) -> bool:
        with pytest.raises(AccessDenied):
            service.begin(context, decision)
        assert decision.target in directory(context)
        trial, _ = service.begin(context, decision)
        barrier.wait(timeout=15)
        try:
            remaining = service.complete(context, trial.id, {}, decision)
        except AccessDenied:
            return False
        assert remaining == [survivor]
        with pytest.raises(AccessDenied):
            service.complete(context, trial.id, {}, decision)
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(confirm, [authenticate(), authenticate()])) == [False, True]


def test_only_one_decision_can_close_the_confirmed_shop_and_revoke_its_sessions() -> None:
    context = authenticate()
    registration, _ = service.begin(context, None)
    assert registration.register
    assert service.complete(context, registration.id, {}, None) is None
    proof, _ = service.begin(context, None)
    shops = service.complete(context, proof.id, {}, None)
    assert shops is not None
    assert len(shops) == 2
    assert {shop.name for shop in shops} == {"Campo FC"}
    by_host = {shop.host: shop for shop in shops}
    first, second = by_host["campo.localhost"], by_host["campo-sul.localhost"]
    decision = Suspension(first, Reason.COMMERCIAL)
    reject_tampering(context, decision)
    decision = reject_obsolete(context, decision)
    revoke(context, decision)
    first_origin, second_origin = "https://" + first.host, "https://" + second.host
    with (
        TestClient(app, base_url=first_origin) as closed,
        TestClient(app, base_url=second_origin) as open_shop,
    ):
        login(closed, first_origin)
        login(open_shop, second_origin)
        contend(decision, second)
        for endpoint in ("/api/storefront", "/api/session"):
            assert closed.get(endpoint).status_code == 404
            assert open_shop.get(endpoint).status_code == 200
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(first.id)})
        assert db.scalar(text("SELECT count(*) FROM sessions")) == 0
        assert db.scalar(text("SELECT count(*) FROM moderation_receipts")) == 1
        assert db.scalar(text("SELECT reason FROM moderation_receipts")) == "commercial"
    # The restore drill must invalidate this unconfirmed decision for the surviving shop.
    pending = authenticate()
    assert directory(pending) == [second]
    service.begin(pending, Suspension(second, Reason.SECURITY))
