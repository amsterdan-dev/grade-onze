"""Authorship belongs to a revision of one group, even for a captain with two roles."""

import json
from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from acceptance import kit, pay
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_campaigns_postgres import User, offer
from test_factory_postgres import art, proof, publish
from test_team_flow_postgres import Document, Squad, buy, post, read, schema, scope, shop
from test_team_flow_postgres import squad as squad

from marketplace.bootstrap.api import app, engine
from marketplace.modules.platform.infrastructure.postgres import digest
from marketplace.modules.platform.tests.test_stores_http import AURORA

pytestmark = pytest.mark.integration


def dual_role(client: TestClient, squad: Squad, policy: str) -> str:
    proposal = offer() | {"captain_email": "lia@example.test", "art_policy": policy}
    result = post(client, squad.editor, "/api/campaigns", proposal)
    path = "/api/campaigns/" + result["id"]
    actions = path + "/actions"
    post(client, squad.editor, actions, {"action": "accept", "revision": 1})
    post(client, squad.editor, actions, {"action": "invite", "email": "ana@example.test"})
    joined = post(client, squad.captain, actions, {"action": "join"})
    buy(client, squad.captain, path, joined["registration_id"], 1)
    post(client, squad.editor, actions, {"action": "close"})
    return str(path)


def deny_sql(squad: Squad, path: str, body: Document) -> None:
    # Cross the application boundary deliberately. The database must independently
    # reject an authored approval, even with a well-formed command in the journal.
    with engine.connect() as db:
        scope(db)
        db.execute(
            text("SELECT set_config('app.purchase_session',:v,true)"),
            {"v": digest(squad.editor.session)},
        )
        ids = {"shop": shop, "campaign": UUID(path.split("/")[-1]), "op": uuid4()}
        db.execute(text("SELECT campaign_record(:shop,:campaign,:op,'test','approve')"), ids)
        with pytest.raises(DBAPIError) as denied:
            db.execute(
                text("""
                    SELECT artwork_record(:shop,:campaign,:op,CAST(:receipt AS jsonb),'{}')
                """),
                ids | {"receipt": json.dumps(body | {"replay": False})},
            )
        assert getattr(denied.value.orig, "sqlstate", "") == "42501"


@pytest.mark.parametrize("policy", ["group", "joint"])
def test_author_cannot_accept_even_the_initial_proof_and_can_recover(
    squad: Squad, policy: str
) -> None:
    with TestClient(app, base_url=AURORA) as client:
        path = dual_role(client, squad, policy)
        team = replace(squad, captain=squad.editor)
        tag, full = proof(client, team, path)
        intent = full if policy == "joint" else full | {"proofs": full["proofs"][:1]}
        art(client, team.editor, path, tag, intent, 403)
        deny_sql(team, path, intent)
        board = read(client, team.editor, path + "/artwork")
        assert all(p["author_is_captain"] and not p["approved"] for p in board["proofs"])
        assert not read(client, team.editor, path + "/factory")["ready"]
        independent_creator(path, full)
        tag, full = proof(client, team, path)
        board = read(client, team.editor, path + "/artwork")
        assert [p["author_is_captain"] for p in board["proofs"]] == [False, True]
        assert [p["revision"] for p in board["proofs"]] == [2, 1]
        if policy == "joint":
            art(client, team.editor, path, tag, full, 403)
            deny_sql(team, path, full)
        else:
            art(client, team.editor, path, tag, full | {"proofs": full["proofs"][:1]})
            tag, full = proof(client, team, path)
            art(client, team.editor, path, tag, full | {"proofs": full["proofs"][1:]}, 403)
        # Passing an unchanged design to a different creator must be possible.
        publish(client, replace(team, editor=team.colleague), path, "Grade Onze", 1)
        tag, full = proof(client, team, path)
        last = full if policy == "joint" else full | {"proofs": full["proofs"][1:]}
        art(client, team.editor, path, tag, last)
        assert read(client, team.editor, path + "/factory")["ready"]
        publish(client, team, path, "Estrela")
        tag, full = proof(client, team, path)
        first = full if policy == "joint" else full | {"proofs": full["proofs"][:1]}
        art(client, team.editor, path, tag, first, 403)
        assert not read(client, team.editor, path + "/factory")["ready"]
        publish(client, replace(team, editor=team.colleague), path, "Estrela")
        tag, full = proof(client, team, path)
        first = full if policy == "joint" else full | {"proofs": full["proofs"][:1]}
        art(client, team.editor, path, tag, first)
        assert read(client, team.editor, path + "/factory")["ready"]


def independent_creator(path: str, body: Document) -> None:
    creator = User("vera")
    with creator.client as client:
        headers = creator.headers
        directory = creator.read()
        assert not directory["editor"]
        assert not directory["items"]
        item = next(i for i in directory["creations"] if i["id"] == path.split("/")[-1])
        assert set(item) == {"id", "model", "team", "grid_revision", "art_policy"}
        for blocked in [path, path + "/factory", "/api/orders?scope=store", "/api/settlements"]:
            assert client.get(blocked, headers=headers).status_code == 403
        url = path + "/artwork"
        current = client.get(url, headers=headers)
        assert current.status_code == 200
        assert not {"roster", "receipts", "members", "choices"} & current.json().keys()
        write = headers | {"If-Match": current.headers["etag"], "Idempotency-Key": str(uuid4())}
        assert client.post(url, headers=write, json=body).status_code == 403
        command = body | {
            "action": "publish",
            "sponsor": "Grade Onze",
            "proofs": body["proofs"][:1],
        }
        write["Idempotency-Key"] = str(uuid4())
        assert client.post(url, headers=write, json=command).status_code == 200
        assert client.post(url, headers=write, json=command).json()["replay"]
        with schema.begin() as db:
            scope(db)
            db.execute(
                text("DELETE FROM artwork_creators WHERE store_id=:s AND actor=:v"),
                {"s": shop, "v": UUID(int=403)},
            )
        try:
            assert client.post(url, headers=write, json=command).status_code == 403
        finally:
            with schema.begin() as db:
                scope(db)
                db.execute(
                    text("INSERT INTO artwork_creators(store_id,actor) VALUES(:s,:v)"),
                    {"s": shop, "v": UUID(int=403)},
                )


@pytest.mark.parametrize("profile", ["shirts", "kit"])
def test_creator_receives_only_totals_by_component_and_size(squad: Squad, profile: str) -> None:
    with TestClient(app, base_url=AURORA) as client:
        if profile == "kit":
            proposal = offer() | {"profile": "kit", "prices": {"kit": 20000}, "art": {"kit": "Mar"}}
            team = post(client, squad.editor, "/api/campaigns", proposal)
            path = f"/api/campaigns/{team['id']}"
            actions = path + "/actions"
            player = post(client, squad.captain, actions, {"action": "accept", "revision": 1})
            choice = kit(player["registration_id"], 1, "Ana", keeper=True)
            pay(
                client,
                squad.captain,
                actions,
                post(client, squad.captain, path + "/uniform", choice),
            )
            post(client, squad.editor, actions, {"action": "close"})
        else:
            path = dual_role(client, squad, "group")
        lead = read(client, squad.editor, path + "/artwork")
    creator = User("vera")
    with creator.client as client, engine.connect() as db:
        scope(db)
        db.execute(
            text("SELECT set_config('app.purchase_session',:v,true)"),
            {"v": digest(client.cookies["__Host-grade"])},
        )
        data = db.scalar(
            text("SELECT artwork_context(:shop,:campaign,false)"),
            {"shop": shop, "campaign": UUID(path.split("/")[-1])},
        )
        assert set(data) == {
            "phase",
            "grid_revision",
            "profile",
            "policy",
            "art",
            "order_revision",
            "totals",
        }
        assert data["totals"]
        assert all(set(row) == {"component", "size", "units"} for row in data["totals"])
        # Release the read lock before the HTTP session refreshes its activity.
        db.rollback()
        assert client.get(path + "/artwork", headers=creator.headers).json() == lead


def test_captain_cannot_reissue_the_same_art_to_clear_approval(squad: Squad) -> None:
    with TestClient(app, base_url=AURORA) as client:
        path = dual_role(client, squad, "group")
        team = replace(squad, captain=squad.editor)
        tag, intent = proof(client, team, path)
        proofs = intent["proofs"]
        command = intent | {"action": "publish", "sponsor": "Grade Onze", "proofs": proofs[:1]}
        art(client, team.editor, path, tag, command, 403)
    versions = {p["group"]: {"id": p["id"], "revision": 1, "sponsor": "Grade Onze"} for p in proofs}
    published = proofs[0] | {"revision": 2}
    versions[published["group"]]["revision"] = 2
    receipt = intent | {"action": "publish", "replay": False, "proofs": [published]}
    with engine.connect() as db:
        scope(db)
        db.execute(
            text("SELECT set_config('app.purchase_session',:v,true)"),
            {"v": digest(squad.editor.session)},
        )
        ids = {"shop": shop, "campaign": UUID(path.split("/")[-1]), "op": uuid4()}
        db.execute(text("SELECT campaign_record(:shop,:campaign,:op,'test','publish')"), ids)
        with pytest.raises(DBAPIError) as denied:
            db.execute(
                text("""
                    SELECT artwork_record(:shop,:campaign,:op,
                        CAST(:receipt AS jsonb),CAST(:versions AS jsonb))
                """),
                ids | {"receipt": json.dumps(receipt), "versions": json.dumps(versions)},
            )
        assert getattr(denied.value.orig, "sqlstate", "") == "23514"
