"""D8 bridges a commercial unit and evidence retained outside the database."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_campaigns_postgres import offer
from test_direct_orders_postgres import event, fill
from test_factory_postgres import command, funded, issued
from test_settlements_postgres import balance
from test_team_flow_postgres import Document, Person, Squad, post, read, schema, scope, shop
from test_team_flow_postgres import squad as squad

from marketplace.bootstrap.api import app
from marketplace.modules.platform.tests.test_stores_http import AURORA

pytestmark = pytest.mark.integration


def facts(item: Document) -> tuple[int, bool]:
    with schema.begin() as db:
        scope(db)
        row = db.execute(
            text("""
            SELECT fulfillment_shipped(:shop,:ord,:line),fulfillment_delivered(:shop,:ord)
        """),
            {"shop": shop, "ord": UUID(item["order_id"]), "line": UUID(item["line"])},
        ).one()
        return row[0], row[1]


def test_d8_pickup_race_and_cancel_after_inspected_return(squad: Squad) -> None:
    buyer, outsider = squad.captain, squad.players[1]
    editor = squad.editor
    with TestClient(app, base_url=AURORA) as client:
        purchase = post(client, buyer, "/api/orders", fill(client, buyer.headers()))
        ref = purchase["id"]
        endpoint = "/api/fulfillment/order/" + ref
        assert client.get(endpoint, headers=outsider.headers()).status_code == 403
        initial = read(client, buyer, endpoint)
        ids = [p["id"] for p in initial["pieces"]]
        assert len(set(ids)) == 2
        check = {"action": "check", "revision": 0, "pieces": ids}
        post(client, editor, endpoint, check, expected=409)
        for action in ("issue", "capture"):
            event(client, buyer.headers(), ref, action)
        post(client, buyer, endpoint, check, expected=403)
        post(client, editor, endpoint, check)
        pickup = {
            "action": "pickup",
            "revision": 1,
            "pieces": ids,
            "proof": "REC-" + uuid4().hex.upper(),
        }
        barrier = Barrier(2, timeout=10)

        def collect(person: Person) -> tuple[int, UUID, Person]:
            key = uuid4()
            with TestClient(app, base_url=AURORA) as station:
                barrier.wait()
                result = station.post(
                    endpoint, headers=person.headers() | {"Idempotency-Key": str(key)}, json=pickup
                )
                return result.status_code, key, person

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(collect, [squad.colleague, editor]))
        assert sorted(status for status, _, _ in results) == [200, 409]
        _, key, winner = next(result for result in results if result[0] == 200)
        replay = post(client, winner, endpoint, pickup, key)
        assert replay["replay"]
        assert replay["shipment"]
        post(client, winner, endpoint, pickup | {"proof": "OUTRO-1"}, key, 409)
        current = read(client, buyer, endpoint)
        first = current["pieces"][0]
        assert facts(first) == (1, True)
        assert len(current["events"]) == 2
        assert current["events"][1]["actor"] is None
        cancel = {
            "reason": "cancel",
            "quantity": 1,
            "line_id": first["line"],
            "amount_cents": purchase["lines"][0]["unit_cents"],
        }
        path = f"/api/orders/{ref}/adjustments"
        post(client, editor, path, cancel, expected=409)
        post(
            client,
            buyer,
            endpoint,
            {"action": "defect", "revision": 2, "pieces": ids[:1], "reason": "Costura aberta"},
        )
        assert facts(first) == (1, False)
        post(
            client,
            editor,
            endpoint,
            {
                "action": "return",
                "revision": 3,
                "pieces": ids[:1],
                "proof": "VOLTA-" + uuid4().hex.upper(),
            },
        )
        assert facts(first) == (0, False)
        post(client, editor, path, cancel, expected=202)
        assert read(client, editor, endpoint)["pieces"][0]["state"] == "cancelled"
        post(
            client,
            editor,
            endpoint,
            {
                "action": "replace",
                "revision": 4,
                "pieces": ids[:1],
                "reason": "Não cobrar",
                "cents": 0,
            },
            expected=409,
        )


def test_direct_cancel_second_unit_before_first_is_returned(squad: Squad) -> None:
    buyer, editor = squad.captain, squad.editor
    with TestClient(app, base_url=AURORA) as client:
        fill(client, buyer.headers())
        cart = read(client, buyer, "/api/cart")
        line = cart["lines"][0]
        modified = post(
            client,
            buyer,
            "/api/cart",
            {
                "action": "edit",
                "line_id": line["id"],
                "intent": cart["intent"],
                "revision": cart["revision"],
                "delivery": None,
                "coupon": None,
                "selection": {k: line[k] for k in ("offer_id", "revision", "sku", "size", "print")}
                | {"quantity": 2},
            },
        )
        purchase = post(
            client,
            buyer,
            "/api/orders",
            {k: modified[k] for k in ("intent", "revision", "total_cents")} | {"destination": None},
        )
        ref = purchase["id"]
        for action in ("issue", "capture"):
            event(client, buyer.headers(), ref, action)
        endpoint = "/api/fulfillment/order/" + ref
        initial = read(client, buyer, endpoint)
        first, second = initial["pieces"][:2]
        assert first["line"] == second["line"]
        assert first["id"] != second["id"]
        post(client, editor, endpoint, {"action": "check", "revision": 0, "pieces": [first["id"]]})
        post(
            client,
            editor,
            endpoint,
            {
                "action": "pickup",
                "revision": 1,
                "proof": "BALCAO-" + uuid4().hex.upper(),
                "pieces": [first["id"]],
            },
        )
        cancel = {
            "reason": "cancel",
            "quantity": 1,
            "line_id": first["line"],
            "amount_cents": line["unit_cents"],
        }
        post(client, editor, f"/api/orders/{ref}/adjustments", cancel, expected=202)
        assert read(client, buyer, endpoint)["pieces"][1]["state"] == "cancelled"
        post(
            client,
            editor,
            endpoint,
            {
                "action": "return",
                "revision": 2,
                "proof": "VOLTA-" + uuid4().hex.upper(),
                "pieces": [first["id"]],
            },
        )
        result = read(client, buyer, endpoint)["pieces"]
        assert [p["state"] for p in result[:2]] == ["returned", "cancelled"]
        assert result[1]["id"] == second["id"]


def test_d8_three_kit_components_block_one_sale_line_and_preserve_the_original(
    squad: Squad,
) -> None:
    with TestClient(app, base_url=AURORA) as client:
        captain, editor = squad.captain, squad.editor
        team = post(
            client,
            editor,
            "/api/campaigns",
            offer() | {"profile": "kit", "prices": {"kit": 20000}, "art": {"kit": "Verde"}},
        )
        path = "/api/campaigns/" + team["id"]
        actions = path + "/actions"
        accepted = post(client, captain, actions, {"action": "accept", "revision": 1})
        membership = {"registration_id": accepted["registration_id"]}
        saved = post(
            client,
            captain,
            path + "/uniform",
            membership
            | {
                "revision": accepted["member_revision"],
                "choice": {
                    "name": "ANA",
                    "number": 1,
                    "role": "keeper",
                    "sizes": {"kit": "G", "shorts": "M", "socks": "P"},
                },
            },
        )
        post(
            client,
            captain,
            actions,
            membership | {"action": "order", "revision": saved["member_revision"]},
        )
        for action in ("issue", "capture"):
            post(client, captain, actions, membership | {"action": "event", "event": action})
        post(client, editor, actions, {"action": "close"})
        board = issued(client, squad, path, 24)
        ids = [p["id"] for p in board["pieces"]]
        for step in ("start", "finish"):
            post(client, editor, path + "/factory", command(board, step, *ids))
        endpoint = "/api/fulfillment/campaign/" + team["id"]
        post(client, editor, endpoint, {"action": "check", "revision": 0, "pieces": ids})
        post(
            client,
            editor,
            endpoint,
            {
                "action": "pickup",
                "revision": 1,
                "pieces": ids,
                "proof": "KIT-" + uuid4().hex.upper(),
            },
        )
        items = read(client, captain, endpoint)["pieces"]
        assert {p["component"] for p in items} == {"green", "shorts", "socks"}
        assert len({p["line"] for p in items}) == 1
        shorts = next(p for p in items if p["component"] == "shorts")
        assert facts(shorts) == (1, True)
        part = {"pieces": [shorts["id"]]}
        post(
            client,
            captain,
            endpoint,
            part | {"action": "request", "revision": 2, "reason": "Calção apertado"},
        )
        post(
            client,
            editor,
            endpoint,
            part | {"action": "return", "revision": 3, "proof": "TROCA-" + uuid4().hex.upper()},
        )
        assert facts(shorts) == (1, False)
        post(
            client,
            editor,
            actions,
            membership | {"action": "adjust", "line_id": shorts["line"], "amount_cents": 20000},
            expected=409,
        )
        post(
            client,
            editor,
            endpoint,
            part
            | {
                "action": "exchange",
                "revision": 4,
                "size": "G",
                "cents": 3000,
                "reason": "Tamanho aprovado",
            },
        )
        final = read(client, captain, endpoint)["pieces"]
        assert final[-1]["source"] == shorts["id"]
        assert final[-1]["size"] == "G"
        assert final[-1]["factory_id"] == board["order_id"]
        assert read(client, captain, path)["receipts"][0]["payment"]["captured_cents"] == 20000


@pytest.mark.parametrize("arrived_late", [False, True])
def test_d8_factory_to_carrier_partial_delivery(squad: Squad, arrived_late: bool) -> None:
    with TestClient(app, base_url=AURORA) as client:
        path = funded(client, squad)
        lot = issued(client, squad, path, 25 if arrived_late else 23)
        endpoint = "/api/fulfillment/campaign/" + path.rsplit("/", 1)[1]
        refs = [p["id"] for p in lot["pieces"]]
        editor = squad.editor
        buyer = squad.players[0]
        assert client.get(endpoint, headers=squad.captain.headers()).status_code == 403
        check = {"action": "check", "revision": 0, "pieces": refs}
        post(client, editor, endpoint, check, expected=409)
        for action in ("start", "finish"):
            post(client, editor, path + "/factory", command(lot, action, *refs))
        post(client, editor, endpoint, check)
        shipped = post(
            client,
            editor,
            endpoint,
            {
                "action": "ship",
                "revision": 1,
                "pieces": refs,
                "proof": "POSTO-" + uuid4().hex.upper(),
            },
        )
        board = read(client, buyer, endpoint)
        assert {p["factory_id"] for p in board["pieces"]} == {lot["order_id"]}
        first = board["pieces"][0]
        assert facts(first) == (1, False)
        cancel = {
            "action": "adjust",
            "registration_id": read(client, buyer, path)["registration_id"],
            "line_id": first["line"],
            "amount_cents": 10000,
        }
        post(client, editor, path + "/actions", cancel, expected=409)
        receive = {"action": "receive", "revision": 2, "pieces": refs[:1]}
        post(client, buyer, endpoint, receive | {"shipment": str(uuid4())}, expected=409)
        post(client, buyer, endpoint, receive | {"shipment": shipped["shipment"]})
        assert facts(first) == (1, False)
        post(
            client,
            buyer,
            endpoint,
            {"action": "missing", "revision": 3, "pieces": refs[1:], "reason": "Não chegou"},
        )
        waiting = balance(client, editor.headers(), first["order_id"])
        assert waiting["held_cents"] == waiting["seller_cents"] > 0
        assert waiting["confirm_cents"] == 0
        late = {
            "action": "receive",
            "revision": 4,
            "pieces": refs[1:],
            "shipment": shipped["shipment"],
        }
        if arrived_late:
            post(client, buyer, endpoint, late | {"shipment": str(uuid4())}, expected=409)
            key = uuid4()
            delivered = post(client, buyer, endpoint, late, key)
            assert post(client, buyer, endpoint, late, key) == delivered | {"replay": True}
            assert delivered["shipment"] == shipped["shipment"]
            done = read(client, buyer, endpoint)
            assert [e["action"] for e in done["events"]][-2:] == ["missing", "receive"]
            assert all(p["state"] == "received" for p in done["pieces"])
            assert facts(first) == (1, True)
            released = balance(client, editor.headers(), first["order_id"])
            assert released["confirm_cents"] == waiting["seller_cents"]
            assert released["transferred_cents"] == 0
            return
        alternate = post(
            client,
            editor,
            endpoint,
            {
                "action": "replace",
                "revision": 4,
                "pieces": refs[1:],
                "reason": "Extravio confirmado",
                "cents": 6500,
            },
        )
        new = alternate["pieces"][-1]
        assert new not in refs
        post(client, buyer, endpoint, late | {"revision": 5}, expected=409)
        post(client, editor, endpoint, {"action": "check", "revision": 5, "pieces": [new]})
        post(
            client,
            editor,
            endpoint,
            {
                "action": "pickup",
                "revision": 6,
                "pieces": [new],
                "proof": "BALCAO-" + uuid4().hex.upper(),
            },
        )
        done = read(client, buyer, endpoint)
        assert done["pieces"][-1]["source"] == refs[1]
        assert done["events"][4]["cents"] is None
        assert facts(first) == (1, True)
