from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from marketplace.bootstrap.api import engine
from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.owner_invites import (
    InviteLimited,
    InviteUnavailable,
)
from marketplace.modules.platform.application.review import (
    AddressTaken,
    ReviewConflict,
    Reviews,
    ReviewUnavailable,
)
from marketplace.modules.platform.application.sellers import Sellers
from marketplace.modules.platform.application.stores import LoginRequired, Stores, UnknownStore
from marketplace.modules.platform.domain.review import Dossier, Verdict
from marketplace.modules.platform.infrastructure.owner_invites import OwnerInvites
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
                "SELECT * FROM owner_invites",
                "SELECT * FROM issue_owner_invite(gen_random_uuid(),'example',NULL)",
                "SELECT revoke_owner_invite(gen_random_uuid(),'example',NULL)",
                "SELECT * FROM team_invites",
                "SELECT * FROM team_changes",
                "SELECT * FROM password_recoveries",
                "SELECT * FROM inspect_team(NULL,NULL,NULL,NULL)",
                "SELECT team_receipt(NULL,NULL,NULL,NULL)",
                "SELECT apply_team_change(NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL)",
                "SELECT * FROM issue_team_invite(gen_random_uuid(),'example','test',NULL)",
                "SELECT revoke_team_invite(gen_random_uuid(),'example','test',NULL)",
            ],
        ),
        (
            reviewer,
            [
                "SELECT * FROM stores",
                "SELECT * FROM seller_applications",
                "SELECT * FROM seller_codes",
                "SELECT * FROM members",
                "SELECT * FROM owner_invites",
                "SELECT * FROM seller_reviews",
                "SELECT * FROM team_invites",
                "SELECT * FROM team_changes",
                "SELECT * FROM password_recoveries",
                "SELECT * FROM issue_recovery(NULL,NULL,NULL)",
                "SELECT consume_recovery(NULL,NULL,NULL)",
                "UPDATE members SET can_edit=true",
                "UPDATE store_owners SET actor=gen_random_uuid()",
                "SELECT team_candidate('example',NULL)",
                "SELECT enroll_team('example',NULL,NULL)",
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


def age_invites(db: Connection, minutes: int = 2) -> None:
    db.execute(
        text("""UPDATE owner_invites SET issued_at=issued_at-make_interval(mins=>:minutes),
            expires_at=expires_at-make_interval(mins=>:minutes)"""),
        {"minutes": minutes},
    )


def test_invitation_bound_to_the_pending_owner_and_serialized_per_store() -> None:
    case = propose("convite-norte")
    invites = OwnerInvites(reviewer)
    with pytest.raises(InviteUnavailable):
        invites.issue(case.protocol, case.address, bytes(32))
    reviews = Reviews(ReviewTransactions(reviewer).transaction, frozenset([case.address]))
    sid = reviews.submit(case, case.address, "FIC-100021", "aprovar").store_id
    assert sid is not None
    with pytest.raises(InviteUnavailable):
        invites.issue(case.protocol, host, bytes(32))

    barrier = Barrier(2, timeout=10)

    def compete(value: int) -> UUID | None:
        barrier.wait()
        try:
            return invites.issue(case.protocol, case.address, bytes([value]) * 32).identifier
        except InviteLimited:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(compete, [1, 2]))
    assert results.count(None) == 1
    first = results[0] or results[1]
    assert first is not None
    with schema.begin() as db:
        assert db.scalar(text("SELECT count(*) FROM owner_invites")) == 0
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(sid)})
        row = db.execute(
            text("""SELECT i.delivery,i.actor=o.actor AS same_owner,m.active,m.can_edit,
                 i.expires_at-i.issued_at AS lifespan
                 FROM owner_invites i JOIN store_owners o USING(store_id)
                 JOIN members m ON (m.store_id,m.actor)=(i.store_id,i.actor)""")
        ).one()
        assert row.delivery == first
        assert row.same_owner
        assert not row.active
        assert not row.can_edit
        assert row.lifespan.total_seconds() == 1800
        age_invites(db)
    second = invites.issue(case.protocol, case.address, bytes([3]) * 32)
    assert second.identifier != first
    assert not invites.revoke(case.protocol, case.address, first)
    assert not invites.revoke(case.protocol, host, None)
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(sid)})
        assert db.scalar(text("SELECT delivery FROM owner_invites WHERE proof IS NOT NULL")) == (
            second.identifier
        )
        assert db.scalar(text("SELECT reason FROM owner_invites WHERE proof IS NULL")) == "replaced"
        assert db.scalar(text("SELECT email FROM members")) == second.recipient
    assert invites.revoke(case.protocol, case.address, None)
    assert not invites.revoke(case.protocol, case.address, None)
    with pytest.raises(InviteLimited):
        invites.issue(case.protocol, case.address, bytes(32))
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(sid)})
        age_invites(db)
    invites.issue(case.protocol, case.address, bytes([4]) * 32)
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(sid)})
        age_invites(db)
    with pytest.raises(InviteLimited):
        invites.issue(case.protocol, case.address, bytes(32))
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(sid)})
        age_invites(db, 31)
    # The expired proof cannot be reinstated. Leave its replacement for the recovery exercise.
    invites.issue(case.protocol, case.address, bytes([5]) * 32)
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(sid)})
        assert db.scalar(text("SELECT count(*) FROM owner_invites WHERE reason='expired'")) == 1
        assert db.scalar(text("SELECT count(*) FROM owner_invites WHERE reason='operator'")) == 1


def test_suspension_and_contact_change_invalidate_invitations() -> None:
    case = propose("convite-sul")
    reviews = Reviews(ReviewTransactions(reviewer).transaction, frozenset([case.address]))
    sid = reviews.submit(case, case.address, "FIC-100022", "aprovar").store_id
    assert sid is not None
    invites = OwnerInvites(reviewer)
    invites.issue(case.protocol, case.address, bytes(32))
    params = {"sid": sid}
    with schema.begin() as db:
        db.execute(
            text("""UPDATE store_hosts SET active=false,suspension_reason='security'
                           WHERE store_id=:sid"""),
            params,
        )
    with pytest.raises(InviteUnavailable):
        invites.issue(case.protocol, case.address, bytes(32))
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(sid)})
        assert db.scalar(text("SELECT reason FROM owner_invites")) == "suspended"
        db.execute(
            text("""UPDATE store_hosts SET active=true,suspension_reason=NULL
                           WHERE store_id=:sid"""),
            params,
        )
        assert db.scalar(text("SELECT count(*) FROM owner_invites WHERE proof IS NOT NULL")) == 0
        age_invites(db)
    invites.issue(case.protocol, case.address, bytes(32))
    with schema.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(sid)})
        db.execute(text("UPDATE members SET email='substituta@example.test'"))
        assert db.scalar(text("SELECT count(*) FROM owner_invites WHERE proof IS NOT NULL")) == 0
    with pytest.raises(InviteUnavailable):
        invites.issue(case.protocol, case.address, bytes(32))
