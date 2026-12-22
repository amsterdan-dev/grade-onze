from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from marketplace.bootstrap.api import engine
from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.review import (
    AddressTaken,
    ReviewConflict,
    Reviews,
    ReviewUnavailable,
)
from marketplace.modules.platform.application.sellers import Sellers
from marketplace.modules.platform.application.stores import LoginRequired, Stores, UnknownStore
from marketplace.modules.platform.domain.review import Dossier, Verdict
from marketplace.modules.platform.infrastructure.postgres import Postgres
from marketplace.modules.platform.infrastructure.review import ReviewTransactions
from marketplace.modules.platform.infrastructure.sellers import SellerApplications

pytestmark = pytest.mark.integration
reviewer = database("grade_review", "REVIEW_PASSWORD")
schema = database("grade_schema", "MIGRATION_PASSWORD")
host = "aurora-norte.localhost"
central = "central.localhost"
desk = Reviews(ReviewTransactions(reviewer).transaction, frozenset([host]))
stores = Stores(Postgres(engine).transaction)


class Mail:
    code: str

    def send(self, recipient: str, protocol: UUID, code: str) -> None:
        self.code = code


def propose(label: str) -> Dossier:
    inbox = Mail()
    intake = Sellers(central, SellerApplications(engine).transaction, inbox)
    result = intake.apply(central, uuid4(), "Aurora", label, f"{uuid4().hex}@example.test")
    with pytest.raises(ReviewUnavailable):
        desk.inspect(result.protocol)
    intake.request_code(central, result.protocol)
    intake.confirm_contact(central, result.protocol, inbox.code)
    return desk.inspect(result.protocol)


def test_review_is_not_an_http_or_store_capability() -> None:
    for role, queries in [
        (
            engine,
            [
                "SELECT * FROM review_dossier(gen_random_uuid())",
                "SELECT * FROM decide_application("
                "gen_random_uuid(),'a','a',1,'FIC-000000','approved')",
                "SELECT * FROM seller_reviews",
                "SELECT * FROM store_owners",
            ],
        ),
        (
            reviewer,
            [
                "SELECT * FROM stores",
                "SELECT * FROM seller_applications",
                "SELECT * FROM seller_codes",
                "SELECT * FROM members",
                "SELECT * FROM seller_reviews",
                "UPDATE store_hosts SET active=true",
            ],
        ),
    ]:
        for sql in queries:
            with role.begin() as db, pytest.raises(DBAPIError) as denied:
                db.execute(text(sql))
            assert getattr(denied.value.orig, "sqlstate", None) == "42501"


def test_hidden_address_decline_and_stale_confirmation() -> None:
    item = propose("reserva-norte")
    with pytest.raises(ReviewUnavailable):
        desk.submit(item, item.address, "FIC-203212", "aprovar")
    with pytest.raises(ReviewConflict):
        desk.submit(
            replace(item, confirmation=item.confirmation + 1), item.address, "FIC-203212", "recusar"
        )
    with pytest.raises(ReviewConflict):
        desk.submit(replace(item, name="Sul"), item.address, "FIC-203212", "recusar")
    result = desk.submit(item, item.address, "FIC-203212", "recusar")
    assert result.verdict == Verdict.DECLINE
    assert result.store_id is None
    assert desk.submit(item, item.address, "FIC-203212", "recusar") == result
    with pytest.raises(ReviewConflict):
        desk.submit(item, item.address, "FIC-109238", "recusar")
    with pytest.raises(UnknownStore):
        stores.storefront(item.address)


def test_host_is_awarded_once_and_owner_cannot_sign_in_before_enrolment() -> None:
    first = propose("aurora-norte")
    second = propose("aurora-norte")
    barrier = Barrier(2, timeout=10)

    def compete(item: Dossier) -> UUID | None:
        barrier.wait()
        try:
            return desk.submit(item, host, "FIC-010101", "aprovar").store_id
        except AddressTaken:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(compete, [first, second]))
    assert results.count(None) == 1
    winner = first if results[0] else second
    identifier = results[0] or results[1]
    assert identifier is not None
    assert desk.submit(winner, host, "FIC-010101", "aprovar").store_id == identifier
    with pytest.raises(ReviewConflict):
        desk.submit(winner, host, "FIC-010101", "recusar")
    assert stores.storefront(host) == "Aurora"
    with schema.begin() as db:
        assert db.scalar(text("SELECT count(*) FROM store_owners")) == 0
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(identifier)})
        member = db.execute(
            text("""SELECT email,active,can_edit FROM members
            JOIN store_owners USING(store_id,actor)""")
        ).one()
        assert not member.active
        assert not member.can_edit
        assert member.email == db.scalar(
            text("SELECT contact FROM seller_applications WHERE protocol=:id"),
            {"id": winner.protocol},
        )
        assert (
            db.scalar(
                text("""SELECT count(*) FROM seller_reviews WHERE store_id=:id
            AND reviewer='grade_review' AND evidence='FIC-010101'"""),
                {"id": identifier},
            )
            == 1
        )
        assert (
            db.scalar(
                text("""SELECT count(*) FROM seller_applications
            WHERE address=:host AND status='pending'"""),
                {"host": host},
            )
            == 1
        )
    with pytest.raises(LoginRequired):
        stores.login(host, member.email, "!pending", "")


def test_failed_transaction_restores_context_and_does_not_publish() -> None:
    dossier = propose("reserva-azul")
    with reviewer.connect() as db, db.begin() as tx:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(UUID(int=1))})
        store = db.scalar(
            text("""
                SELECT shop FROM decide_application(:id,:name,:host,:proof,'FIC-000987','approved')
            """),
            {
                "id": dossier.protocol,
                "name": dossier.name,
                "host": dossier.address,
                "proof": dossier.confirmation,
            },
        )
        assert store is not None
        assert db.scalar(text("SELECT current_setting('app.store_id')")) == str(UUID(int=1))
        tx.rollback()
    with pytest.raises(UnknownStore):
        stores.storefront(dossier.address)
    with schema.begin() as check:
        assert (
            check.scalar(
                text("SELECT count(*) FROM seller_reviews WHERE protocol=:id"),
                {"id": dossier.protocol},
            )
            == 0
        )
