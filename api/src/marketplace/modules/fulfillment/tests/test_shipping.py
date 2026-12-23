from copy import deepcopy

import pytest

from marketplace.modules.fulfillment.domain.shipping import (
    DeliveryConflict,
    Document,
    assemble,
    change,
)


def ready() -> Document:
    return {
        "revision": 0,
        "delivery": "shipping",
        "editor": True,
        "actor": "a",
        "pieces": [
            {
                "id": x,
                "order_id": "sale",
                "line": "kit",
                "state": "ready",
                "allowed": True,
                "source": None,
                "size": "M",
            }
            for x in ("camisa", "calcao", "meiao")
        ],
    }


def test_a_later_return_does_not_replace_the_cancelled_ordinal() -> None:
    line = {
        "order_id": "00000000-0000-0000-0000-000000000001",
        "line": "camisa",
        "allowed": True,
        "quantity": 2,
        "cancelled": 1,
        "cancelled_units": [2],
    }
    shipped = assemble({"lines": [line], "prior": []})["pieces"][0]
    returned = shipped | {"state": "returned"}
    board = assemble({"lines": [line], "prior": [returned]})
    assert [p["state"] for p in board["pieces"]] == ["returned", "cancelled"]


@pytest.mark.parametrize("active", [True, False])
def test_an_exchange_after_a_replacement_inherits_current_factory_permission(active: bool) -> None:
    # The exchange and its predecessor have the same revision. The database may sort the
    # newer UUID first, so the parent's position cannot determine eligibility for dispatch.
    line = {
        "id": "original",
        "factory_id": "order",
        "order_id": "sale",
        "line": "kit",
        "allowed": active,
        "quantity": 1,
        "cancelled": 0,
    }
    piece = assemble({"lines": [line], "prior": []})["pieces"][0]
    old = piece | {"state": "superseded"}
    again = old | {"id": "replacement", "source": "original"}
    new = piece | {"id": "exchange", "source": "replacement", "allowed": not active}
    result = assemble({"lines": [line], "prior": [old, new, again]})
    current = next(p for p in result["pieces"] if p["id"] == "exchange")
    assert current["allowed"] is active


def act(board: Document, action: str, pieces: list[str], **data: object) -> Document:
    return change(
        board, {"revision": board["revision"], "action": action, "pieces": pieces, **data}
    )


def test_missing_shorts_not_an_entire_delivery() -> None:
    board = ready()
    all_pieces = ["camisa", "calcao", "meiao"]
    original = deepcopy(board)
    checked = act(board, "check", all_pieces)
    sent = act(checked, "ship", all_pieces, proof="POSTO-42")
    assert original == board
    assert {p["shipment"] for p in sent["pieces"]} == {sent["shipment"]}
    for verb in ["ship", "pickup"]:
        with pytest.raises(DeliveryConflict):
            act(sent, verb, all_pieces, proof="POSTO-43")
    partial = act(sent, "receive", ["camisa", "meiao"], shipment=sent["shipment"])
    assert [p["state"] for p in partial["pieces"]] == ["received", "transit", "received"]
    missing = act(partial, "missing", ["calcao"], reason="Faltou no pacote")
    replacement = act(missing, "replace", ["calcao"], cents=1875, reason="Extravio conferido")
    old, new = replacement["pieces"][1::2]
    assert old["state"] == "superseded"
    assert new["source"] == "calcao"
    assert new["id"] != "calcao"
    assert new["state"] == "ready"
    with pytest.raises(DeliveryConflict):
        act(replacement, "replace", ["calcao"], cents=0, reason="Nova tentativa")


def test_found_unit_keeps_the_same_parcel_and_cannot_be_replaced_as_missing() -> None:
    checked = act(ready(), "check", ["camisa"])
    sent = act(checked, "ship", ["camisa"], proof="AR-21")
    missing = act(sent, "missing", ["camisa"], reason="Pacote incompleto")
    with pytest.raises(DeliveryConflict):
        act(missing, "receive", ["camisa"], shipment="outra")
    late = act(missing, "receive", ["camisa"], shipment=sent["shipment"])
    assert late["pieces"][0] == sent["pieces"][0] | {"state": "received"}
    with pytest.raises(DeliveryConflict):
        act(late, "replace", ["camisa"], cents=0, reason="Extravio")
    replacement = act(missing, "replace", ["camisa"], cents=0, reason="Extravio")
    with pytest.raises(DeliveryConflict):
        act(replacement, "receive", ["camisa"], shipment=sent["shipment"])


def test_refuse_unavailable_piece_and_mixed_duplicate_or_stale_selection() -> None:
    board = ready()
    with pytest.raises(DeliveryConflict):
        act(board, "check", ["camisa"], proof="SEM-DESPACHO")
    board["pieces"][1]["allowed"] = False
    for requested in [["calcao"], ["camisa", "calcao"], ["camisa", "camisa"], ["estranha"], []]:
        with pytest.raises(DeliveryConflict):
            act(board, "check", requested)
    with pytest.raises(DeliveryConflict):
        change(board, {"revision": 1, "action": "check", "pieces": ["camisa"]})


def test_pickup_requires_proof_and_exchange_requires_inspection() -> None:
    board = act(ready() | {"delivery": "pickup"}, "check", ["camisa"])
    with pytest.raises(DeliveryConflict):
        act(board, "ship", ["camisa"], proof="POSTO-82")
    with pytest.raises(DeliveryConflict):
        act(board, "pickup", ["camisa"])
    picked = act(board, "pickup", ["camisa"], proof="BALCAO-61")
    assert picked["pieces"][0]["state"] == "received"
    ticket = act(picked, "defect", ["camisa"], reason="Costura solta")
    with pytest.raises(DeliveryConflict):
        act(ticket, "exchange", ["camisa"], size="G", cents=1200, reason="Troca")
    back = act(ticket, "return", ["camisa"], proof="LOJA-63")
    exchanged = act(back, "exchange", ["camisa"], size="G", cents=1200, reason="Troca")
    assert exchanged["pieces"][-1]["size"] == "G"
    assert exchanged["pieces"][-1]["line"] == "kit"
    assert exchanged["pieces"][-1]["source"] == "camisa"
