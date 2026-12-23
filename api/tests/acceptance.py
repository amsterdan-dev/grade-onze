"""One fictitious buyer, two stores and a real PostgreSQL commit before an interruption."""

import multiprocessing
import os
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from test_campaigns_postgres import User, offer
from test_catalog_postgres import change, mare_editor
from test_catalog_postgres import read as catalog
from test_direct_orders_postgres import event, orders, write
from test_factory_postgres import approve, command, issued, publish
from test_marketplace_postgres import central, market
from test_settlements_postgres import balance, deliver, request
from test_support_postgres import suspend
from test_team_flow_postgres import Document, Person, Squad, post, read
from test_team_flow_postgres import squad as squad

from marketplace.bootstrap.api import app
from marketplace.modules.platform.tests.test_stores_http import AURORA, MARE

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module", autouse=True)
def isolated() -> None:
    if os.getenv("ENVIRONMENT") != "test" or os.getenv("DB_NAME") != "grade_acceptance":
        pytest.fail("The joint journey requires the isolated grade_acceptance database.")


def buy_one() -> str:
    athlete = User("ana", MARE)
    with athlete.client as client, TestClient(app, base_url=MARE) as office:
        headers = athlete.headers
        seller = mare_editor(office)
        shop = client.get("/api/shop").json()
        assert shop["distinct_prints"] is False
        item = next(row for row in shop["items"] if row["sku"] == "ORLA-27")
        cart = client.get("/api/cart", headers=headers).json()
        choice = {
            "offer_id": item["offer_id"],
            "revision": item["revision"],
            "sku": "ORLA-27-AZ",
            "size": "M",
            "quantity": 1,
            "print": "ANA 12",
        }
        body = {
            "intent": cart["intent"],
            "revision": cart["revision"],
            "action": "add",
            "selection": choice,
            "delivery": None,
            "line_id": None,
            "coupon": None,
        }
        result = client.post("/api/cart", headers=write(headers), json=body)
        assert result.status_code == 200
        cart = result.json()
        terms = {k: cart[k] for k in ("revision", "intent", "total_cents")} | {"destination": None}
        key = write(headers)
        created = client.post(orders, headers=key, json=terms)
        assert created.status_code == 200
        assert client.post(orders, headers=key, json=terms).json() == created.json()
        ref: str = created.json()["id"]
        assert event(client, headers, ref, "timeout")["status"] == "uncertain"
        assert event(client, headers, ref, "reconcile")["status"] == "pending"
        paid = event(client, headers, ref, "capture")
        assert event(client, headers, ref, "capture") == paid
        assert paid["captured_cents"] == 15990
        assert paid["excess_cents"] == 0
        assert paid["seller_cents"] is None
        deliver(office, seller, ref)
        statement = office.get(f"{orders}/{ref}?scope=store", headers=seller)
        assert statement.status_code == 200
        payment = statement.json()["payment"]
        assert payment["commission_cents"] == 800
        assert payment["seller_cents"] == 15190
        print("Maré · um pedido. Aviso repetido. R$ 159,90 = R$ 8,00 + R$ 151,90.")
        return ref


def kit(member: str, number: int, name: str, *, keeper: bool = False) -> Document:
    return {
        "registration_id": member,
        "revision": 0,
        "choice": {
            "name": name,
            "number": number,
            "role": "keeper" if keeper else "player",
            "sizes": {"kit": "G" if keeper else "M", "shorts": "M", "socks": "P"},
        },
    }


def pay(client: TestClient, buyer: Person, actions: str, selected: Document) -> Document:
    member = {"registration_id": selected["registration_id"]}
    order = member | {"action": "order", "revision": selected["member_revision"]}
    post(client, buyer, actions, order)
    notice = member | {"action": "event"}
    post(client, buyer, actions, notice | {"event": "issue"})
    return post(client, buyer, actions, notice | {"event": "capture"})


def enroll(client: TestClient, team: Squad) -> tuple[str, str]:
    offer_data = offer(12) | {"profile": "kit", "prices": {"kit": 20000}, "art": {"kit": "Farol"}}
    proposal = post(client, team.editor, "/api/campaigns", offer_data)
    path = f"/api/campaigns/{proposal['id']}"
    actions = path + "/actions"
    accepted = post(client, team.captain, actions, {"action": "accept", "revision": 1})
    captain = accepted["registration_id"]
    names = (
        "Luz",
        "Elisa",
        "Clara",
        "Marina",
        "Lara",
        "Patrícia",
        "Flor",
        "Mel",
        "Isa",
        "Sol",
        "Bela",
    )
    for i, number in enumerate((10, 2, 3, 4, 5, 6, 7, 8, 9, 1, 11)):
        player = team.players[i]
        invitation = {"action": "invite", "email": f"jogo-{player.actor.hex}@example.test"}
        post(client, team.captain, actions, invitation)
        member = post(client, player, actions, {"action": "join"})["registration_id"]
        uniform = kit(member, number, names[i], keeper=number == 1)
        chosen = post(client, player, path + "/uniform", uniform)
        paid = pay(client, player, actions, chosen)
        if i == 0:
            error = post(
                client, team.captain, path + "/uniform", kit(captain, 10, "Ana"), expected=409
            )
            assert error["code"] == "number_taken"
        if i == 9:
            assert paid["counts"] == {"kit": 10}
            assert paid["sizes"]["blue"]["M"] == 9
            assert paid["sizes"]["green"]["G"] == 1
            assert paid["sizes"]["shorts"]["M"] == paid["sizes"]["socks"]["P"] == 10
    post(client, team.editor, actions, {"action": "close"}, expected=409)
    selected = post(client, team.captain, path + "/uniform", kit(captain, 12, "Ana"))
    paid = pay(client, team.captain, actions, selected)
    assert paid["counts"] == {"kit": 12}
    receipt = paid["receipts"][0]
    assert receipt["number"] == 12
    closed = post(client, team.editor, actions, {"action": "close"})
    assert len(closed["receipts"]) == 12
    assert sum(r["number"] == 10 for r in closed["receipts"]) == 1
    print("Aurora · a 10 ficou com a primeira atleta. A capitã escolheu a 12. Doze kits pagos.")
    return path, receipt["payment"]["order_id"]


def make_lot(client: TestClient, team: Squad, path: str) -> Document:
    staff = team.editor
    factory = path + "/factory"
    board = issued(client, team, path, 28)
    assert len(board["pieces"]) == 36
    first = next(p for p in board["pieces"] if p["component"] == "blue")
    for step in ("start", "finish"):
        post(client, staff, factory, command(board, step, first["id"]))
    publish(client, team, path, "Estrela da Barra")
    assert read(client, staff, factory)["state"] == "suspended"
    other = next(p["id"] for p in board["pieces"] if p["id"] != first["id"])
    post(client, staff, factory, command(board, "start", other), expected=409)
    decision = command(
        board, "remake", first["id"], confirmed=True, reason="Novo patrocinador", cents=3000
    )
    post(client, staff, factory, decision)
    resume = command(board, "resume", confirmed=True)
    post(client, staff, factory, resume, expected=409)
    approve(client, team, path)
    post(client, staff, factory, resume)
    revised = read(client, staff, factory)
    retired = next(p for p in revised["pieces"] if p["id"] == first["id"])
    assert retired["state"] == "retired"
    assert retired["art_revision"] == 1
    new = next(p for p in revised["pieces"] if p["source"] == first["id"])
    assert new["sponsor"] == "Estrela da Barra"
    assert new["art_revision"] == 2
    assert new["line"] == first["line"]
    assert new["origin"] == 2
    assert revised["capacity"]["units"] == 37
    ids = [p["id"] for p in revised["pieces"] if p["state"] == "pending"]
    assert len(ids) == 36
    for step in ("start", "finish"):
        post(client, staff, factory, command(revised, step, *ids))
    print("Fábrica · uma peça da primeira revisão preservada. 36 liberadas após o novo aceite.")
    return read(client, staff, factory)


def test_complete_journey(squad: Squad) -> None:
    sale = buy_one()
    with TestClient(app, base_url=AURORA) as client:
        assert client.get("/api/shop").json()["distinct_prints"] is True
        wrong = client.get(f"{orders}/{sale}?scope=store", headers=squad.editor.headers())
        assert wrong.status_code == 404
        path, ticket = enroll(client, squad)
        assert ticket != sale
        lot = make_lot(client, squad, path)
        assert lot["revision"] == 2
        endpoint = "/api/fulfillment/campaign/" + path.rsplit("/", 1)[1]
        receive_lot(client, squad, endpoint, lot, ticket)
        verify_balances(client, squad, endpoint, ticket)
    check_publication()


def lose_receipt(editor: Person, endpoint: str, body: Document, operation: UUID) -> None:
    """The client process dies after commit, before communicating the receipt."""
    with TestClient(app, base_url=AURORA) as client:
        post(client, editor, endpoint, body, operation)
        os._exit(75)


def correct_after_interruption(
    client: TestClient, staff: Person, endpoint: str, item: Document, revision: int
) -> None:
    correction = {
        "action": "replace",
        "pieces": [item["id"]],
        "revision": revision,
        "reason": "Costura aberta",
        "cents": 3000,
    }
    key = uuid4()
    child = multiprocessing.get_context("spawn").Process(
        target=lose_receipt, args=(staff, endpoint, correction, key)
    )
    child.start()
    child.join(60)
    if child.is_alive():
        child.kill()
        child.join()
    assert child.exitcode == 75
    fresh = read(client, staff, endpoint)
    replacements = [p for p in fresh["pieces"] if p["source"] == item["id"]]
    assert len(replacements) == 1
    replacement = replacements[0]
    assert replacement["line"] == item["line"]
    assert replacement["order_id"] == item["order_id"]
    for attr in ("factory_id", "origin", "proof_id", "art_revision", "size", "component"):
        assert replacement[attr] == item[attr]
    replay = post(client, staff, endpoint, correction, key)
    assert replay["replay"]
    assert set(replay["pieces"]) == {item["id"], replacement["id"]}
    post(client, staff, endpoint, correction, expected=409)
    assert read(client, staff, endpoint) == fresh
    part = {"pieces": [replacement["id"]]}
    post(client, staff, endpoint, part | {"action": "check", "revision": revision + 1})
    pickup = {"action": "pickup", "revision": revision + 2, "proof": "RET-0002"}
    post(client, staff, endpoint, part | pickup)
    print(
        "Correção · o cliente caiu depois da gravação. Uma reposição, com linha e arte preservadas."
    )


def receive_lot(client: TestClient, team: Squad, endpoint: str, lot: Document, ticket: str) -> None:
    staff = team.editor
    desk = read(client, staff, endpoint)
    pieces = desk["pieces"]
    assert len(pieces) == 36
    finished = {p["id"] for p in lot["pieces"] if p["state"] == "finished"}
    ids = [p["id"] for p in pieces]
    assert finished == set(ids)
    assert {p["factory_id"] for p in pieces} == {lot["order_id"]}
    post(client, staff, endpoint, {"action": "check", "revision": 0, "pieces": ids})
    sent = post(
        client,
        staff,
        endpoint,
        {
            "action": "ship",
            "revision": 1,
            "pieces": ids,
            "proof": "ENT-0001",
        },
    )
    transit = {"action": "receive", "shipment": sent["shipment"]}
    others = [p["id"] for p in pieces if p["order_id"] != ticket]
    assert len(others) == 33
    post(client, staff, endpoint, transit | {"revision": 2, "pieces": others})
    board = read(client, staff, endpoint)
    complete = {p["order_id"] for p in board["pieces"] if p["state"] == "received"}
    assert len(complete) == 11
    assert ticket not in complete
    own = read(client, team.captain, endpoint)["pieces"]
    assert len(own) == 3
    assert all(p["order_id"] == ticket for p in own)
    post(
        client, team.captain, endpoint, transit | {"revision": 3, "pieces": [p["id"] for p in own]}
    )
    shorts = next(p for p in own if p["component"] == "shorts")
    part = {"pieces": [shorts["id"]]}
    defect = {"action": "defect", "revision": 4, "reason": "Calção com costura aberta"}
    post(client, team.captain, endpoint, part | defect)
    blocked = balance(client, staff.headers(), ticket)
    assert blocked["held_cents"] == 19000
    assert blocked["confirm_cents"] == 0
    assert not blocked["delivered"]
    post(client, staff, endpoint, part | {"action": "return", "revision": 5, "proof": "DEV-0001"})
    print("Expedição · onze kits entregues. Repasse do décimo segundo retido por um calção.")
    correct_after_interruption(client, staff, endpoint, shorts, 6)


def verify_balances(client: TestClient, team: Squad, endpoint: str, ticket: str) -> None:
    staff = team.editor
    board = read(client, staff, endpoint)
    assert sum(p["state"] == "received" for p in board["pieces"]) == 36
    assert sum(p["state"] == "superseded" for p in board["pieces"]) == 1
    costs = [e["cents"] for e in board["events"] if e["action"] == "replace"]
    assert costs == [3000]
    ids = {p["order_id"] for p in board["pieces"]}
    rows = read(client, staff, "/api/settlements")["rows"]
    kits = [r for r in rows if r["order_id"] in ids]
    assert len(kits) == 12
    assert all(r["delivered"] and r["confirm_cents"] == 19000 for r in kits)
    assert sum(r["captured_cents"] for r in kits) == 240000
    assert sum(r["seller_cents"] for r in kits) == 228000
    assert sum(r["commission_cents"] for r in kits) == 12000
    assert all(r["excess_cents"] == r["pending_cents"] == r["held_cents"] == 0 for r in kits)
    transfer = request(next(r for r in kits if r["order_id"] == ticket), "confirm")
    target = f"/api/settlements/{ticket}/events"
    key = uuid4()
    receipt = post(client, staff, target, transfer, key)
    assert post(client, staff, target, transfer, key) == receipt | {"replay": True}
    assert balance(client, staff.headers(), ticket)["transferred_cents"] == 19000
    print("Saldo · 12 kits. R$ 2.400,00 = R$ 120,00 + R$ 2.280,00. Um repasse de R$ 190,00.")


def check_publication() -> None:
    with TestClient(app, base_url=central) as visitor, TestClient(app, base_url=MARE) as office:
        url = market + "?q=ORLA-27"
        before = visitor.get(url).json()["items"]
        assert [p["product"]["unit_cents"] for p in before] == [14990, 15990]
        seller = mare_editor(office)
        hidden = {"name": "Visitante inédita", "unit_cents": 23700}
        draft = change(office, seller, catalog(office, seller), "save", hidden)
        assert visitor.get(url).json()["items"] == before
        pulled = change(office, seller, draft, "withdraw")
        assert visitor.get(url).json()["items"] == before[:1]
        change(office, seller, pulled, "publish")
        assert visitor.get(url).json()["items"][1]["product"]["unit_cents"] == 23700
        suspend(UUID(int=2), "commercial")
        assert visitor.get(url).json()["items"] == before[:1]
        assert office.get("/api/shop").status_code == 404
        print("Coleções · rascunho privado, retirada e suspensão da Maré. Aurora preservada.")
