"""Exercise the real unique index with independent grade_app sessions."""

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from queue import Queue
from threading import Barrier
from time import monotonic, sleep
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from marketplace.bootstrap.api import app, engine
from marketplace.bootstrap.database import database
from marketplace.modules.campaigns.domain.roster import NumberTaken, normalize_number
from marketplace.modules.campaigns.infrastructure.roster import Roster
from marketplace.modules.platform.infrastructure.postgres import digest
from marketplace.modules.platform.tests.test_stores_http import AURORA, MARE

pytestmark = pytest.mark.integration
schema = database("grade_schema", "MIGRATION_PASSWORD")
aurora, mare = UUID(int=1), UUID(int=2)
ana, bia = UUID(int=401), UUID(int=402)


@dataclass(frozen=True, repr=False)
class Sessions:
    first: str
    second: str
    editor: str
    neighbour: str


@pytest.fixture(scope="module")
def sessions() -> Sessions:
    def proof(name: str, origin: str = AURORA) -> str:
        with TestClient(app, base_url=origin) as client:
            credentials = {
                "email": f"{name}@example.test",
                "password": os.environ["DEMO_PASSWORD"],
            }
            response = client.post("/api/session", headers={"Origin": origin}, json=credentials)
            assert response.status_code == 200
            return digest(client.cookies["__Host-grade"])

    return Sessions(proof("ana"), proof("bia"), proof("lia"), proof("ana", MARE))


def context(db: Connection, shop: UUID, session: str = "") -> None:
    db.execute(text("SET LOCAL statement_timeout='12s'"))
    db.execute(
        text("""
            SELECT set_config('app.store_id',:shop,true),
                   set_config('app.purchase_session',:session,true)
        """),
        {"shop": str(shop), "session": session},
    )


@dataclass(frozen=True)
class Team:
    shop: UUID
    campaign: UUID
    first: UUID
    second: UUID

    def roster(self, db: Connection, session: str) -> Roster:
        context(db, self.shop, session)
        return Roster(db, self.shop, self.campaign)


@contextmanager
def team(
    *,
    exclusive: bool = True,
    shop: UUID = aurora,
    campaign: UUID | None = None,
    invite_second: bool = True,
) -> Iterator[Team]:
    group = Team(shop, campaign or uuid4(), uuid4(), uuid4())
    scope = {"shop": shop, "campaign": group.campaign}
    members = [(ana, group.first)]
    if invite_second:
        members.append((bia, group.second))
    with schema.begin() as db:
        context(db, shop)
        db.execute(
            text("""
                INSERT INTO campaigns(store_id,id,captain,phase,exclusive_numbers,closes_at,rules)
                VALUES(:shop,:campaign,:captain,'open',:policy,now()+interval '1 day','{}')
            """),
            {**scope, "captain": ana, "policy": exclusive},
        )
        for actor, member in members:
            db.execute(
                text("""
                    INSERT INTO campaign_members(store_id,campaign_id,id,actor)
                    VALUES(:shop,:campaign,:member,:actor)
                """),
                {**scope, "member": member, "actor": actor},
            )
    try:
        yield group
    finally:
        with schema.begin() as db:
            context(db, shop)
            db.execute(
                text("""
                    DELETE FROM roster_assignments WHERE store_id=:shop AND campaign_id=:campaign
                """),
                scope,
            )
            db.execute(
                text("DELETE FROM campaign_members WHERE store_id=:shop AND campaign_id=:campaign"),
                scope,
            )
            db.execute(text("DELETE FROM campaigns WHERE store_id=:shop AND id=:campaign"), scope)


@pytest.mark.parametrize("exclusive", [True, False])
def test_two_members_claim_ten_in_parallel(sessions: Sessions, exclusive: bool) -> None:
    barrier = Barrier(2, timeout=10)
    with team(exclusive=exclusive) as group:

        def claim(member: UUID, session: str, raw: str) -> bool:
            with engine.begin() as db:
                roster = group.roster(db, session)
                barrier.wait()
                try:
                    roster.assign(member, normalize_number(raw))
                except NumberTaken:
                    assert 10 in roster.numbers().values()
                    return False
                return True

        with ThreadPoolExecutor(2) as pool:
            first = pool.submit(claim, group.first, sessions.first, "010")
            second = pool.submit(claim, group.second, sessions.second, "10")
            outcomes = [first.result(timeout=20), second.result(timeout=20)]
        assert sum(outcomes) == (1 if exclusive else 2)
        with engine.connect() as db:
            numbers = group.roster(db, sessions.editor).numbers()
            assert numbers == {
                member: 10
                for member, won in zip((group.first, group.second), outcomes, strict=True)
                if won
            }


def test_waiter_wins_when_the_first_transaction_aborts(sessions: Sessions) -> None:
    waiting: Queue[int] = Queue()
    with team() as group, ThreadPoolExecutor(1) as pool:

        def claim_after_abort() -> None:
            with engine.begin() as db:
                roster = group.roster(db, sessions.second)
                waiting.put(db.execute(text("SELECT pg_backend_pid()")).scalar_one())
                roster.assign(group.second, 10)

        with engine.connect() as db:
            group.roster(db, sessions.first).assign(group.first, 10)
            result = pool.submit(claim_after_abort)
            pid = waiting.get(timeout=10)
            limit = monotonic() + 8
            while not db.scalar(
                text("SELECT pg_backend_pid()=ANY(pg_blocking_pids(:pid))"), {"pid": pid}
            ):
                if monotonic() > limit or result.done():
                    pytest.fail("The second claim never waited on the uncommitted number")
                sleep(0.01)
            db.rollback()
        result.result(timeout=10)
        with engine.connect() as db:
            assert group.roster(db, sessions.first).numbers() == {group.second: 10}


def test_second_shirt_reuses_the_assignment_and_a_rejected_change_keeps_it(
    sessions: Sessions,
) -> None:
    with team() as group:
        with engine.begin() as db:
            first = group.roster(db, sessions.first)
            first.assign(group.first, 10)
            first.assign(group.first, 10)
        with engine.begin() as db:
            second = group.roster(db, sessions.second)
            second.assign(group.second, 11)
            with pytest.raises(NumberTaken):
                second.assign(group.second, 10)
            assert second.numbers() == {group.first: 10, group.second: 11}
        with engine.begin() as db:
            first = group.roster(db, sessions.first)
            first.release(group.first)
            first.release(group.first)
        with engine.begin() as db:
            second = group.roster(db, sessions.second)
            second.assign(group.second, 10)
            assert second.numbers() == {group.second: 10}
        with schema.connect() as db:
            context(db, aurora)
            rows = db.execute(
                text("""
                    SELECT member_id,number,reason FROM roster_assignments
                    WHERE store_id=:shop AND campaign_id=:campaign
                """),
                {"shop": aurora, "campaign": group.campaign},
            ).all()
            assert len(rows) == 3
            assert set(rows) == {
                (group.first, 10, "member"),
                (group.second, 11, "changed"),
                (group.second, 10, None),
            }


@contextmanager
def denied(db: Connection, expected: str = "42501") -> Iterator[None]:
    with pytest.raises(DBAPIError) as error, db.begin_nested():
        yield
    assert getattr(error.value.orig, "sqlstate", None) == expected


def test_same_ten_in_another_team_and_in_the_neighbour_shop(sessions: Sessions) -> None:
    with (
        team() as same,
        team() as another,
        team(shop=mare, campaign=same.campaign) as neighbour,
        engine.begin() as db,
    ):
        for group, proof in (
            (same, sessions.first),
            (another, sessions.first),
            (neighbour, sessions.neighbour),
        ):
            roster = group.roster(db, proof)
            roster.assign(group.first, 10)
            assert roster.numbers() == {group.first: 10}
        with denied(db):
            Roster(db, aurora, same.campaign).numbers()
        with denied(db):
            roster.assign(same.first, 11)
        with denied(db):
            same.roster(db, sessions.neighbour).numbers()


def test_membership_session_owner_and_campaign_policy_are_required(sessions: Sessions) -> None:
    with team(invite_second=False) as group:
        with engine.begin() as db:
            assert not db.scalar(
                text("""
                    SELECT has_table_privilege(current_user,'roster_assignments',
                        'SELECT,INSERT,UPDATE,DELETE')
                """)
            )
            with denied(db):
                group.roster(db, "").numbers()
            with denied(db):
                group.roster(db, sessions.second).numbers()
            with denied(db):
                group.roster(db, sessions.second).assign(group.first, 10)
            with denied(db):
                group.roster(db, sessions.second).release(group.first)
            with denied(db, "23514"):
                group.roster(db, sessions.first)
                db.execute(
                    text("SELECT roster_assign(:shop,:campaign,:member,100)"),
                    {"shop": group.shop, "campaign": group.campaign, "member": group.first},
                )
        with schema.connect() as db:
            context(db, group.shop)
            # Even a maintenance writer cannot bypass the exclusive policy.
            with denied(db, "23503"):
                db.execute(
                    text("""
                        INSERT INTO roster_assignments(
                            store_id,campaign_id,member_id,number,exclusive_numbers
                        ) VALUES(:shop,:campaign,:member,10,false)
                    """),
                    {"shop": group.shop, "campaign": group.campaign, "member": group.first},
                )


def test_expiration_requires_an_explicit_release_by_an_editor(sessions: Sessions) -> None:
    with team() as group:
        with engine.begin() as db:
            group.roster(db, sessions.first).assign(group.first, 10)
        with schema.begin() as db:
            context(db, group.shop)
            db.execute(
                text("""
                    UPDATE campaigns SET closes_at=clock_timestamp()-interval '1 minute'
                    WHERE store_id=:shop AND id=:campaign
                """),
                {"shop": group.shop, "campaign": group.campaign},
            )
        with engine.begin() as db:
            member = group.roster(db, sessions.first)
            with denied(db):
                member.assign(group.first, 11)
            with denied(db):
                member.release(group.first)
            assert member.numbers() == {group.first: 10}
            editor = group.roster(db, sessions.editor)
            editor.release(group.first)
            assert editor.numbers() == {}
        with schema.connect() as db:
            context(db, group.shop)
            assert (
                db.scalar(
                    text("""
                        SELECT reason FROM roster_assignments
                        WHERE store_id=:shop AND campaign_id=:campaign
                    """),
                    {"shop": group.shop, "campaign": group.campaign},
                )
                == "expired"
            )
