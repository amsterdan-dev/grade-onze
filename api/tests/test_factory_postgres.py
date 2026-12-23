"""Real spending and authorization boundaries, using only the local payment simulator."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from test_team_flow_postgres import Document, Person, Squad, buy, campaign, post, read
from test_team_flow_postgres import squad as squad

from marketplace.bootstrap.api import app
from marketplace.modules.platform.tests.test_stores_http import AURORA

pytestmark = pytest.mark.integration


def funded(client: TestClient, team: Squad, *, group: bool = False, full: bool = False) -> str:
    path, members = campaign(
        client, team, policy="group" if group else "joint", minimum=10 if full else 1
    )
    for n, player in enumerate(team.players if full else team.players[:1], 1):
        buy(client, player, path, members[n - 1], n)
    post(client, team.editor, path + "/actions", {"action": "close"})
    return path


def proof(client: TestClient, team: Squad, path: str) -> tuple[str, Document]:
    result = client.get(path + "/artwork", headers=team.captain.headers())
    assert result.status_code == 200
    board = result.json()
    scopes = [
        {
            "id": p["id"],
            "group": p["group"],
            "revision": p["revision"],
            "quantity": board["counts"][p["group"]],
        }
        for p in board["proofs"]
    ]
    return result.headers["etag"], {
        "action": "approve",
        "grid_revision": board["grid_revision"],
        "proofs": scopes,
    }


def art(
    client: TestClient,
    person: Person,
    path: str,
    tag: str | None,
    body: Document,
    status: int = 200,
    key: str = "",
) -> Document:
    headers = person.headers() | {"Idempotency-Key": key or str(uuid4())}
    if tag is not None:
        headers["If-Match"] = tag
    result = client.post(path + "/artwork", json=body, headers=headers)
    assert result.status_code == status
    data: Document = result.json()
    return data


def publish(client: TestClient, team: Squad, path: str, name: str, index: int = 0) -> None:
    tag, body = proof(client, team, path)
    art(
        client,
        team.editor,
        path,
        tag,
        body | {"action": "publish", "sponsor": name, "proofs": [body["proofs"][index]]},
    )


def approve(client: TestClient, team: Squad, path: str) -> None:
    tag, body = proof(client, team, path)
    art(client, team.captain, path, tag, body)


@pytest.mark.parametrize("group", [False, True])
def test_b5_t2_t7_scoped_approval_and_same_key_after_republication(
    squad: Squad, group: bool
) -> None:
    with TestClient(app, base_url=AURORA) as client:
        path = funded(client, squad, group=group, full=True)
        assert client.get(path + "/artwork", headers=squad.players[0].headers()).status_code == 403
        for sponsor in ("Clube", "Futebol"):
            for i in (0, 1):
                publish(client, squad, path, sponsor, i)
        tag, body = proof(client, squad, path)
        assert [item["revision"] for item in body["proofs"]] == [3, 3]
        assert [item["quantity"] for item in body["proofs"]] == [15, 10]
        partial = body | {"proofs": body["proofs"][:1]}
        art(client, squad.captain, path, tag, body if group else partial, 409)
        intent = partial if group else body
        for invalid, status in [
            (None, 428),
            ("*", 400),
            (f"{tag}, {tag}", 400),
            ("W/" + tag, 412),
            ('"old"', 412),
        ]:
            art(client, squad.captain, path, invalid, intent, status)
        art(client, squad.editor, path, tag, intent, 403)
        key = str(uuid4())
        original = art(client, squad.captain, path, tag, intent, key=key)
        board = read(client, squad.editor, path + "/artwork")
        assert [item["approved"] for item in board["proofs"]] == [True, not group]
        publish(client, squad, path, "Novo patrocinador")
        new, _ = proof(client, squad, path)
        assert new != tag
        assert art(client, squad.captain, path, tag, intent, key=key) == original | {"replay": True}
        art(client, squad.captain, path, new, intent, 409, key)
        art(client, squad.captain, path, tag, intent, 412)
        assert not read(client, squad.editor, path + "/factory")["ready"]


def command(board: Document, action: str, *pieces: str, **data: object) -> Document:
    return (
        {key: board[key] for key in ("revision", "order_id", "grid_revision")}
        | {"action": action, "pieces": list(pieces)}
        | data
    )


def issued(client: TestClient, team: Squad, path: str, day: int) -> Document:
    desk = path + "/factory"
    assert client.get(desk, headers=team.captain.headers()).status_code == 403
    assert not read(client, team.editor, desk)["ready"]
    approve(client, team, path)
    board = read(client, team.editor, desk)
    assert board["ready"]
    issue = command(board, "release", start=f"2090-06-{day:02d}T08:00:00-03:00", hours=4)
    key = uuid4()
    receipt = post(client, team.editor, desk, issue, key, 201)
    assert post(client, team.editor, desk, issue, key) == receipt | {"replay": True}
    post(client, team.editor, desk, issue, expected=409)
    return read(client, team.editor, desk)


def test_d3_two_stations_one_cut_and_linked_remake(squad: Squad) -> None:
    with TestClient(app, base_url=AURORA) as client:
        path = funded(client, squad)
        desk = path + "/factory"
        board = issued(client, squad, path, 1)
        first, second = board["pieces"]
        attempt = command(board, "start", first["id"])
        barrier = Barrier(2, timeout=8)

        def compete(person: Person) -> tuple[int, Person, str]:
            key = str(uuid4())
            with TestClient(app, base_url=AURORA) as other:
                barrier.wait()
                result = other.post(
                    desk, headers=person.headers() | {"Idempotency-Key": key}, json=attempt
                )
                return result.status_code, person, key

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(compete, (squad.editor, squad.colleague)))
        assert sorted(r[0] for r in results) == [200, 409]
        _, winner, key = next(r for r in results if r[0] == 200)
        replay = client.post(
            desk, headers=winner.headers() | {"Idempotency-Key": key}, json=attempt
        ).json()
        assert replay["replay"]
        assert not replay["authorized"]
        other = command(board, "start", second["id"])
        post(
            client,
            squad.editor,
            desk,
            command(board, "start", first["id"], second["id"]),
            expected=409,
        )
        post(client, squad.editor, desk, command(board, "finish", first["id"]))
        publish(client, squad, path, "Patrocínio novo")
        stopped = read(client, squad.editor, desk)
        assert stopped["state"] == "suspended"
        assert stopped["pieces"][0]["state"] == "held"
        post(client, squad.editor, desk, other, expected=409)
        post(
            client,
            squad.editor,
            desk,
            command(board, "uncut", first["id"], reason="Dúvida", confirmed=True),
            expected=409,
        )
        remake = command(
            board, "remake", first["id"], reason="Corte conferido", confirmed=True, cents=3000
        )
        post(client, squad.editor, desk, remake)
        approve(client, squad, path)
        post(client, squad.editor, desk, command(board, "resume", confirmed=True))
        revised = read(client, squad.editor, desk)
        assert revised["revision"] == 2
        assert revised["order_id"] == board["order_id"]
        assert revised["capacity"]["units"] == 3
        prior = next(p for p in revised["pieces"] if p["id"] == first["id"])
        assert prior["state"] == "retired"
        assert prior["origin"] == 1
        fresh = next(p for p in revised["pieces"] if p["source"] == first["id"])
        assert fresh["origin"] == 2
        assert fresh["state"] == "pending"
        assert any(
            e["cents"] == 3000 and e["actor"] == str(squad.editor.actor) for e in revised["events"]
        )
        post(client, squad.editor, desk, other, expected=409)
        post(client, squad.editor, desk, command(revised, "start", fresh["id"]))


@pytest.mark.parametrize("suffix", ["artwork", "factory"])
def test_parallel_browser_read_uses_one_session_and_one_locked_campaign(
    squad: Squad, suffix: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlalchemy import Connection, text
    from test_team_flow_postgres import schema, scope, shop

    from marketplace.modules.platform.public import StoreAccess

    with TestClient(app, base_url=AURORA) as client:
        path = funded(client, squad)
        resolve = StoreAccess.resolve
        attempts = 0

        def touch(
            self: StoreAccess, db: Connection, host: str, credentials: tuple[str, str] | None
        ) -> tuple[UUID, UUID | None]:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                db.execute(text("SELECT 1"))
                with schema.begin() as other:
                    scope(other)
                    other.execute(
                        text("""
                        UPDATE sessions SET last_seen=clock_timestamp()
                        WHERE store_id=:shop AND actor=:person
                    """),
                        {"shop": shop, "person": squad.editor.actor},
                    )
            return resolve(self, db, host, credentials)

        monkeypatch.setattr(StoreAccess, "resolve", touch)
        read(client, squad.editor, path + "/" + suffix)
        assert attempts == 1


def test_reuse_requires_a_live_line_and_must_be_reconfirmed_after_a_new_sponsor(
    squad: Squad,
) -> None:
    with TestClient(app, base_url=AURORA) as client:
        path = funded(client, squad)
        desk = path + "/factory"
        board = issued(client, squad, path, 10)
        piece = board["pieces"][0]
        post(client, squad.editor, desk, command(board, "start", piece["id"]))
        post(client, squad.editor, desk, command(board, "suspend", reason="Conferir tecido"))
        decision = command(
            board, "reuse", piece["id"], reason="Peça intacta", confirmed=True, cents=200
        )
        post(client, squad.editor, desk, decision)
        publish(client, squad, path, "Novo apoio")
        held = read(client, squad.editor, desk)["pieces"][0]
        assert held["state"] == "held"
        assert held["required"]
        post(client, squad.editor, desk, decision)
        receipt = read(client, squad.editor, path)["receipts"][0]
        post(
            client,
            squad.editor,
            path + "/actions",
            {
                "action": "adjust",
                "line_id": piece["line"],
                "registration_id": receipt["member_id"],
                "amount_cents": 10000,
            },
        )
        changed = read(client, squad.editor, desk)
        assert changed["pieces"][0]["state"] == "held"
        assert not changed["pieces"][0]["required"]
        post(
            client,
            squad.editor,
            desk,
            decision | {"grid_revision": changed["grid_revision"]},
            expected=409,
        )
        post(
            client,
            squad.editor,
            desk,
            decision | {"action": "remake", "grid_revision": changed["grid_revision"]},
        )
        assert read(client, squad.editor, desk)["pieces"][0]["state"] == "retired"


def test_publication_prepared_before_issue_cannot_suspend_the_new_order(squad: Squad) -> None:
    with TestClient(app, base_url=AURORA) as client:
        path = funded(client, squad)
        desk = path + "/factory"
        approve(client, squad, path)
        old = client.get(path + "/artwork", headers=squad.editor.headers())
        _, body = proof(client, squad, path)
        intent = body | {
            "action": "publish",
            "sponsor": "Outro apoio",
            "proofs": body["proofs"][:1],
        }
        board = read(client, squad.editor, desk)
        post(
            client,
            squad.editor,
            desk,
            command(board, "release", start="2090-06-12T08:00:00-03:00", hours=2),
            expected=201,
        )
        art(client, squad.editor, path, old.headers["etag"], intent, 412)
        assert read(client, squad.editor, desk)["state"] == "authorized"
        fresh = client.get(path + "/artwork", headers=squad.editor.headers())
        assert fresh.json()["released"]
        assert fresh.json()["order_revision"] == 1
        art(client, squad.editor, path, fresh.headers["etag"], intent)
        assert read(client, squad.editor, desk)["state"] == "suspended"
