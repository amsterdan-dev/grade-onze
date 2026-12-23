"""B6, T3 and the inventory side of D3 on independent application connections."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Connection, text
from test_campaigns_postgres import User

from marketplace.bootstrap.database import database
from marketplace.modules.inventory.public import Capacity, CapacityConflict
from marketplace.modules.platform.infrastructure.postgres import digest
from marketplace.modules.platform.tests.test_stores_http import MARE

pytestmark = pytest.mark.integration
schema = database("grade_schema", "MIGRATION_PASSWORD")
runtime = database("grade_app", "DB_PASSWORD")
aurora, mare = UUID(int=1), UUID(int=2)
eight = datetime(2091, 5, 15, 8, tzinfo=timezone(timedelta(hours=-3)))
hour = timedelta(hours=1)


@dataclass(frozen=True, repr=False)
class Team:
    id: UUID
    store: UUID
    proof: str

    @contextmanager
    def desk(self, proof: str | None = None) -> Iterator[Capacity]:
        with runtime.begin() as db:
            scope(db, self.store)
            db.execute(
                text("SELECT set_config('app.purchase_session',:proof,true)"),
                {"proof": self.proof if proof is None else proof},
            )
            yield Capacity(db, self.store, self.id)


def scope(db: Connection, shop: UUID) -> None:
    db.execute(text("SELECT set_config('app.store_id',:store,true)"), {"store": str(shop)})


@pytest.fixture(scope="module")
def proofs() -> Iterator[tuple[str, str, str, str]]:
    first, second, neighbour, athlete = User("lia"), User("lia"), User("rita", MARE), User("bia")

    def proof(user: User) -> str:
        return digest(user.client.cookies["__Host-grade"])

    try:
        yield proof(first), proof(second), proof(neighbour), proof(athlete)
    finally:
        for user in (first, second, neighbour, athlete):
            user.client.close()


@pytest.fixture
def teams(proofs: tuple[str, str, str, str]) -> Iterator[tuple[Team, Team, Team]]:
    a, b, c, _ = proofs
    first = Team(uuid4(), aurora, a)
    group = first, Team(uuid4(), aurora, b), Team(first.id, mare, c)
    with schema.begin() as db:
        for team in group:
            scope(db, team.store)
            db.execute(
                text("""
                    INSERT INTO campaigns(
                        store_id,id,captain,phase,exclusive_numbers,closes_at,rules,grid_revision
                    ) VALUES(:shop,:campaign,:captain,'review',true,clock_timestamp(),
                        jsonb_build_object('name','Ensaio de capacidade'),1)
                """),
                {"shop": team.store, "campaign": team.id, "captain": UUID(int=401)},
            )
    try:
        yield group
    finally:
        for team in group:
            with team.desk() as capacity:
                capacity.release()


def compete(
    first: Team, second: Team, offset: int, hours: int, left: int, right: int
) -> list[bool]:
    barrier = Barrier(2, timeout=10)

    def reserve(team: Team, when: datetime, count: int) -> bool:
        with team.desk() as capacity:
            before = capacity.status()
            barrier.wait()
            try:
                capacity.reserve(when, hours, {"blue": count})
            except CapacityConflict:
                # Intentionally commit the losing transaction. It must have written nothing.
                assert not before["materials"]
                return False
            return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(reserve, first, eight, left)
        b = pool.submit(reserve, second, eight + offset * hour, right)
        return [a.result(), b.result()]


@pytest.mark.parametrize(("offset", "right", "wins"), [(1, 12, 1), (2, 12, 2), (1, 8, 2)])
def test_b6_and_t3_overlap_adjacency_and_exact_capacity(
    teams: tuple[Team, Team, Team], offset: int, right: int, wins: int
) -> None:
    first, second, _ = teams
    with first.desk() as desk:
        original = desk.status()["stock"]["blue"]
    granted = compete(first, second, offset, 2, 12, right)
    assert sum(granted) == wins
    used = (12 if granted[0] else 0) + (right if granted[1] else 0)
    for index, team in enumerate((first, second)):
        with team.desk() as desk:
            result = desk.status()
        assert result["stock"]["blue"] == original - used
        if not granted[index]:
            assert result["start"] is None
            assert result["materials"] == {}
            assert result["remaining"] == {}
            continue
        at = eight if index == 0 else eight + offset * hour
        assert result["start"] == at.isoformat()
        assert result["hours"] == 2
        assert result["units"] == (12 if index == 0 else right)
        exact = (4, 0) if index == 0 else (0, 6)
        free = exact if right == 8 else (4, 4)
        assert result["remaining"] == {
            at.isoformat(): free[0],
            (at + hour).isoformat(): free[1],
        }


def test_shared_material_cannot_be_promised_twice_on_different_days(
    teams: tuple[Team, Team, Team],
) -> None:
    first, second, _ = teams
    with first.desk() as desk:
        available = desk.status()["stock"]["blue"]
    amount = available // 2 + 1
    assert sum(compete(first, second, 48, 30, amount, amount)) == 1
    with second.desk() as desk:
        assert desk.status()["stock"]["blue"] == available - amount


def test_d3_adjustments_only_consume_the_delta_and_rework_keeps_the_original(
    teams: tuple[Team, Team, Team],
) -> None:
    first, _, _ = teams
    with first.desk() as desk:
        baseline = desk.status()
        desk.reserve(eight, 3, {"blue": 15, "white": 10})
        initial = desk.status()
        assert set(initial["remaining"].values()) == {1}
        desk.reserve(eight, 3, {"blue": 14, "white": 10})
        changed = desk.status()
        assert set(changed["remaining"].values()) == {2}
        assert changed["stock"]["blue"] == initial["stock"]["blue"] + 1
        assert changed["stock"]["white"] == initial["stock"]["white"]
        desk.reserve(eight, 3, {"white": 10, "blue": 14})
        assert desk.status() == changed
        desk.reserve(eight, 3, {"white": 11, "blue": 14})
        assert desk.status()["stock"]["white"] == initial["stock"]["white"] - 1
        desk.release()
        desk.release()
        assert desk.status() == baseline
    with schema.begin() as db:
        scope(db, first.store)
        count = db.scalar(
            text("SELECT count(*) FROM capacity_history WHERE store_id=:s AND campaign_id=:c"),
            {"s": first.store, "c": first.id},
        )
        assert count == 4


def test_failed_changes_preserve_the_previous_reservation_and_other_store(
    teams: tuple[Team, Team, Team],
) -> None:
    first, second, neighbour = teams
    with first.desk() as desk:
        desk.reserve(eight, 2, {"green": 12})
    with second.desk() as desk:
        desk.reserve(eight + hour, 2, {"socks": 8})
        current = desk.status()
        with pytest.raises(CapacityConflict):
            desk.reserve(eight + hour, 2, {"socks": 9, "shorts": 1})
        with pytest.raises(CapacityConflict):
            desk.reserve(eight + 3 * hour, 2, {"socks": 8})
        with pytest.raises(CapacityConflict):
            desk.reserve(eight + hour, 3, {"socks": 8})
        assert desk.status() == current
    with neighbour.desk() as desk:
        desk.reserve(eight, 2, {"green": 20})
        assert set(desk.status()["remaining"].values()) == {0}


def test_only_a_store_editor_with_a_session_can_manage_capacity(
    teams: tuple[Team, Team, Team], proofs: tuple[str, str, str, str]
) -> None:
    first, _, neighbour = teams
    for proof in ("", neighbour.proof, proofs[3]):
        with pytest.raises(CapacityConflict), first.desk(proof) as desk:
            desk.status()
        with pytest.raises(CapacityConflict), first.desk(proof) as desk:
            desk.reserve(eight, 1, {"blue": 1})
        with pytest.raises(CapacityConflict), first.desk(proof) as desk:
            desk.release()
    with runtime.begin() as db:
        for table in ("capacity_reservations", "capacity_history"):
            assert not db.scalar(
                text("SELECT has_table_privilege(:table,'SELECT,INSERT,UPDATE,DELETE')"),
                {"table": table},
            )
