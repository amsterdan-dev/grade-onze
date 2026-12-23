"""D3 at the workshop. A commercial decision suspends a real, issued order."""

from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from threading import Event
from time import monotonic, sleep
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_factory_postgres import approve, command, funded, issued
from test_team_flow_postgres import Document, Person, Squad, post, read, schema, scope, shop
from test_team_flow_postgres import squad as squad

from marketplace.bootstrap.api import app
from marketplace.modules.platform.tests.test_stores_http import AURORA
from marketplace.modules.production.public import OrderJournal

pytestmark = pytest.mark.integration


def movements(team: str) -> list[str]:
    with schema.begin() as db:
        scope(db)
        return list(
            db.scalars(
                text("""
                    SELECT action FROM capacity_history
                    WHERE store_id=:shop AND campaign_id=:team ORDER BY sequence_no
                """),
                {"shop": shop, "team": UUID(team)},
            )
        )


def issue_full(client: TestClient, team: Squad, path: str, day: int) -> Document:
    closed = read(client, team.editor, path)
    assert closed["phase"] == "review"
    assert closed["counts"] == {"blue": 15, "white": 10}
    assert not closed["expired"]
    board = issued(client, team, path, day=day)
    assert board["grid_revision"] == closed["grid_revision"]
    return board


def cancel_one(
    client: TestClient, team: Squad, path: str, board: Document, group: str
) -> tuple[Document, str]:
    desk, actions = path + "/factory", path + "/actions"
    assert board["state"] == "authorized"
    assert board["capacity"]["materials"] == {"blue": 15, "white": 10}
    assert len(board["pieces"]) == 25
    (sale,) = read(client, team.players[-1], path)["receipts"]
    member = sale["member_id"]
    line = next(item["id"] for item in sale["lines"] if item["group"] == group)
    proposal = {
        "action": "adjust",
        "registration_id": member,
        "line_id": line,
        "amount_cents": 10_000,
    }
    key = uuid4()
    pending = post(client, team.editor, actions, proposal, key)
    assert pending["blocked"]
    replay = post(client, team.editor, actions, proposal, key)
    post(client, team.editor, actions, proposal, expected=409)
    stopped = read(client, team.editor, desk)
    assert stopped["state"] == "suspended"
    assert stopped["revision"] == board["revision"]
    assert stopped["order_id"] == board["order_id"]
    assert stopped["capacity"] == board["capacity"]
    assert sum(event["action"] == "suspend" for event in stopped["events"]) == 1
    old_start = command(board, "start", board["pieces"][0]["id"])
    post(client, team.editor, desk, old_start, expected=409)
    recovered = read(client, team.players[-1], path)
    (claim,) = recovered["receipts"][0]["payment"]["adjustments"]
    assert claim["line_id"] == line
    event = {
        "action": "event",
        "registration_id": member,
        "event": "refund",
        "adjustment_id": claim["id"],
    }
    first = post(client, team.editor, actions, event)
    settled = post(client, team.editor, actions, event)
    blue, white = (14, 10) if group == "blue" else (15, 9)
    for state in (pending, replay, recovered, first, settled):
        assert state["phase"] == "review"
        assert state["in_production"]
        assert state["grid_revision"] == board["grid_revision"] + 1
        assert state["counts"] == {"blue": blue, "white": white}
        assert state["missing"] == {"blue": 0, "white": 10 - white}
    assert not settled["blocked"]
    post(client, team.editor, actions, {"action": "close"}, expected=409)
    return settled, line


def test_d3_reapprove_and_release_only_one_blue_unit_on_the_original_order(squad: Squad) -> None:
    with TestClient(app, base_url=AURORA) as client:
        path = funded(client, squad, full=True)
        desk = path + "/factory"
        original = issue_full(client, squad, path, day=4)
        current, line = cancel_one(client, squad, path, original, "blue")
        previous = read(client, squad.editor, desk)
        post(client, squad.editor, desk, command(previous, "resume", confirmed=True), expected=409)
        approve(client, squad, path)
        ready = read(client, squad.editor, desk)
        post(client, squad.editor, desk, command(ready, "resume"), expected=409)
        intent = command(ready, "resume", confirmed=True)
        key = uuid4()
        accepted = post(client, squad.editor, desk, intent, key)
        assert not accepted["replay"]
        assert post(client, squad.editor, desk, intent, key)["replay"]
        post(client, squad.editor, desk, intent, expected=409)
        after = read(client, squad.editor, desk)
        assert after["state"] == "authorized"
        assert after["order_id"] == original["order_id"]
        assert after["revision"] == original["revision"] + 1
        assert after["capacity"]["units"] == 24
        assert after["capacity"]["materials"] == {"blue": 14, "white": 10}
        assert after["capacity"]["stock"]["blue"] == original["capacity"]["stock"]["blue"] + 1
        assert set(original["capacity"]["remaining"].values()) == {3}
        assert set(after["capacity"]["remaining"].values()) == {4}
        assert [p["line"] for p in after["pieces"] if p["state"] == "retired"] == [line]
        assert sum(p["state"] == "pending" for p in after["pieces"]) == 24
        assert movements(current["id"]) == ["reserve", "adjust"]


def test_d3_joint_compensation_keeps_the_first_refund_and_releases_the_bench_once(
    squad: Squad,
) -> None:
    with TestClient(app, base_url=AURORA) as client:
        path = funded(client, squad, full=True)
        desk, actions = path + "/factory", path + "/actions"
        original = issue_full(client, squad, path, day=5)
        current, line = cancel_one(client, squad, path, original, "white")
        assert not current["expired"]
        stopped = read(client, squad.editor, desk)
        post(client, squad.editor, desk, command(stopped, "resume", confirmed=True), expected=409)
        post(client, squad.editor, desk, command(stopped, "compensate"), expected=409)
        intent = command(stopped, "compensate", confirmed=True, reason="Conferido sem cortes")
        key = uuid4()
        accepted = post(client, squad.editor, desk, intent, key)
        assert not accepted["replay"]
        assert post(client, squad.editor, desk, intent, key)["replay"]
        post(client, squad.editor, desk, intent, expected=409)
        phase = read(client, squad.editor, path)
        assert phase["phase"] == "refunding"
        assert phase["blocked"]
        assert phase["counts"] == {"blue": 0, "white": 0}
        assert phase["grid_revision"] == current["grid_revision"] + 1
        assert movements(current["id"]) == ["reserve", "release"]
        returned = read(client, squad.editor, desk)["capacity"]
        assert returned["start"] is None
        assert returned["remaining"] == {}
        assert returned["materials"] == {}
        for color, units in (("blue", 15), ("white", 10)):
            assert returned["stock"][color] == original["capacity"]["stock"][color] + units

        notices: list[Document] = []
        receipts = phase["receipts"]
        assert sum(item["payment"]["refunded_cents"] for item in receipts) == 10_000
        assert sum(item["payment"]["pending_cents"] for item in receipts) == 240_000
        for order in receipts:
            for claim in order["payment"]["adjustments"]:
                if claim["line_id"] == line:
                    assert claim["status"] == "refunded"
                    continue
                notices.append(
                    {
                        "action": "event",
                        "registration_id": order["member_id"],
                        "event": "refund",
                        "adjustment_id": claim["id"],
                    }
                )
        assert len(notices) == 24
        assert len({notice["adjustment_id"] for notice in notices}) == 24
        for notice in notices[:-1]:
            pending = post(client, squad.editor, actions, notice)
            assert pending["phase"] == "refunding"
            assert pending["blocked"]
        final_key = uuid4()
        post(client, squad.editor, actions, notices[-1], final_key)
        final = post(client, squad.editor, actions, notices[-1], final_key)
        assert final["phase"] == "cancelled"
        assert not final["blocked"]
        assert final["grid_revision"] == phase["grid_revision"]
        assert sum(item["payment"]["refunded_cents"] for item in final["receipts"]) == 250_000
        assert all(not item["payment"]["pending_cents"] for item in final["receipts"])
        assert movements(current["id"]) == ["reserve", "release"]


@pytest.mark.parametrize("first", ["suspend", "start"])
def test_d3_the_second_station_must_wait_for_the_first_commit(
    squad: Squad, first: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    with TestClient(app, base_url=AURORA) as client:
        path = funded(client, squad)
        desk = path + "/factory"
        board = issued(client, squad, path, day=6 if first == "suspend" else 7)
        piece = board["pieces"][0]["id"]
        second = "start" if first == "suspend" else "suspend"
        bodies = {
            "start": command(board, "start", piece),
            "suspend": command(board, "suspend", reason="Conferência na bancada"),
        }
        key = uuid4()
        holding: Queue[int] = Queue()
        commit = Event()
        record = OrderJournal.record

        def pause(
            journal: OrderJournal, token: UUID, request: Document, receipt: Document, lot: Document
        ) -> None:
            record(journal, token, request, receipt, lot)
            if token == key:
                holding.put(journal.db.execute(text("SELECT pg_backend_pid()")).scalar_one())
                assert commit.wait(timeout=8)

        def act(staff: Person, action: str, token: UUID, expected: int) -> Document:
            with TestClient(app, base_url=AURORA) as other:
                return post(other, staff, desk, bodies[action], token, expected)

        # Pause after writing the real order and verify an actual PostgreSQL wait.
        monkeypatch.setattr(OrderJournal, "record", pause)
        with ThreadPoolExecutor(max_workers=2) as pool:
            winner = pool.submit(act, squad.editor, first, key, 200)
            try:
                pid = holding.get(timeout=6)
                status = 409 if second == "start" else 200
                waiter = pool.submit(act, squad.colleague, second, uuid4(), status)
                deadline = monotonic() + 4
                with schema.connect() as observer:
                    while not observer.scalar(
                        text("""
                            SELECT EXISTS(SELECT FROM pg_locks l
                                WHERE NOT l.granted AND :pid=ANY(pg_blocking_pids(l.pid)))
                        """),
                        {"pid": pid},
                    ):
                        if waiter.done() or monotonic() > deadline:
                            pytest.fail("The second station never waited on the first")
                        sleep(0.01)
            finally:
                commit.set()
            assert winner.result()["authorized"] == (first == "start")
            waiter.result()

        stopped = read(client, squad.editor, desk)
        assert stopped["state"] == "suspended"
        assert stopped["order_id"] == board["order_id"]
        assert stopped["revision"] == board["revision"]
        assert stopped["pieces"][0]["id"] == piece
        assert stopped["pieces"][0]["state"] == ("held" if first == "start" else "pending")
        assert stopped["pieces"][1]["state"] == "pending"
        history = [e["action"] for e in stopped["events"]]
        expected = ["release", "start", "suspend"] if first == "start" else ["release", "suspend"]
        assert history == expected
        replay = post(client, squad.editor, desk, bodies[first], key)
        assert replay["replay"]
        assert not replay["authorized"]
        post(client, squad.editor, desk, bodies["start"], expected=409)
        if first == "start":
            resume = command(stopped, "resume", confirmed=True)
            post(client, squad.editor, desk, resume, expected=409)
            decision = command(stopped, "uncut", piece, confirmed=True, reason="Sem corte físico")
            post(client, squad.editor, desk, decision)
            checked = read(client, squad.editor, desk)
            assert checked["pieces"][0]["state"] == "pending"
            assert checked["capacity"] == board["capacity"]
