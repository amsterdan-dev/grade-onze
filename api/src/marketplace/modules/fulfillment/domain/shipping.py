"""Physical identity survives a second parcel, return or replacement."""

from copy import deepcopy
from typing import Any
from uuid import UUID, uuid4, uuid5

type Document = dict[str, Any]

_fields = {
    "check": set(),
    "ship": {"proof"},
    "pickup": {"proof"},
    "receive": {"shipment"},
    "missing": {"reason"},
    "request": {"reason"},
    "defect": {"reason"},
    "return": {"proof"},
    "exchange": {"reason", "size", "cents"},
    "replace": {"reason", "cents"},
}


class DeliveryConflict(Exception):
    pass


class DeliveryDenied(Exception):
    pass


def require(condition: object) -> None:
    if not condition:
        raise DeliveryConflict


def assemble(snapshot: Document) -> Document:
    """Merge the immutable sales list with confirmed work, without writing during a read."""
    prior = {p["id"]: p for p in snapshot.pop("prior")}
    pieces: list[Document] = []
    removed = set()
    for raw in snapshot.pop("lines"):
        line = raw.copy()
        quantity = line.pop("quantity")
        cancelled = line.pop("cancelled")
        if line.get("factory_id") and cancelled:
            removed.add((line["order_id"], line["line"]))
        ordinals = set(line.pop("cancelled_units", []))
        legacy = cancelled - len(ordinals)
        ordinals.update(range(quantity - legacy + 1, quantity + 1))
        batch = []
        for unit in range(1, quantity + 1):
            uid = line.get("id") or str(uuid5(UUID(line["order_id"]), f"{line['line']}:{unit}"))
            piece = prior.pop(uid, None) or line | {
                "id": uid,
                "state": "ready",
                "source": None,
                "unit": unit,
                "shipment": None,
            }
            piece["allowed"] = line["allowed"]
            batch.append(piece)
        # A direct replacement carries its predecessor's commercial unit number.
        if not line.get("factory_id"):
            batch.extend(p for p in prior.values() if p["line"] == line["line"])
            for p in batch:
                prior.pop(p["id"], None)
                p["allowed"] = line["allowed"]
        for p in batch:
            if p["unit"] in ordinals and p["state"] != "superseded":
                p.update(state="cancelled", allowed=False)
        pieces.extend(batch)
    # Follow the entire chain to its factory piece. A new unit and its predecessor can
    # have the same revision, so their database order does not establish ancestry.
    production = {p["id"]: p["allowed"] for p in pieces}
    for piece in prior.values():
        if (piece["order_id"], piece["line"]) in removed:
            if piece["state"] != "superseded":
                piece.update(state="cancelled", allowed=False)
            pieces.append(piece)
        elif piece["source"]:
            source = piece["source"]
            seen = {piece["id"]}
            while source in prior and source not in seen:
                seen.add(source)
                source = prior[source]["source"]
            piece["allowed"] = production.get(source, False)
            pieces.append(piece)
    return snapshot | {"pieces": pieces}


def change(board: Document, body: Document) -> Document:
    require(body["revision"] == board["revision"])
    refs = body["pieces"]
    updated = deepcopy(board)
    chosen = [p for p in updated["pieces"] if p["id"] in refs]
    require(chosen and len(chosen) == len(refs))
    action = body["action"]
    require(body.keys() - {"action", "revision", "pieces"} == _fields.get(action))
    if not board["editor"] and (
        action not in ("receive", "missing", "defect", "request")
        or any(p["owner"] != board["actor"] for p in chosen)
    ):
        raise DeliveryDenied
    require(all(p["state"] not in ("cancelled", "superseded") for p in chosen))
    if action in ("check", "ship", "pickup", "replace", "exchange"):
        require(all(p["allowed"] for p in chosen))
    if action in ("missing", "defect", "request", "replace", "exchange"):
        require(body.get("reason") and len(chosen) == 1)
    if action in ("pickup", "ship", "return"):
        require(body.get("proof"))
    shipment = None
    if action == "check":
        require(all(p["state"] == "ready" for p in chosen))
        for p in chosen:
            p["state"] = "checked"
    elif action in ("ship", "pickup"):
        require(board["delivery"] in ("choice", "shipping" if action == "ship" else "pickup"))
        require(all(p["state"] == "checked" for p in chosen))
        shipment = str(uuid4())
        for p in chosen:
            p.update(shipment=shipment, state="transit" if action == "ship" else "received")
    elif action == "receive":
        shipment = body.get("shipment")
        require(
            shipment
            and all(
                p["state"] in ("transit", "missing") and p["shipment"] == shipment for p in chosen
            )
        )
        for p in chosen:
            p["state"] = "received"
    elif action in ("missing", "defect", "request"):
        require(chosen[0]["state"] == ("transit" if action == "missing" else "received"))
        chosen[0]["state"] = action
    elif action == "return":
        require(all(p["state"] in ("defect", "request", "received") for p in chosen))
        for p in chosen:
            p["state"] = "returned"
    else:
        require(action in ("replace", "exchange") and "cents" in body)
        original = chosen[0]
        require(
            original["state"] == "returned"
            or (action == "replace" and original["state"] == "missing")
        )
        size = body.get("size") if action == "exchange" else original["size"]
        require(size and (action != "exchange" or size != original["size"]))
        original["state"] = "superseded"
        updated["pieces"].append(
            original
            | {
                "id": str(uuid4()),
                "source": original["id"],
                "size": size,
                "state": "ready",
                "shipment": None,
            }
        )
    updated.update(revision=board["revision"] + 1, shipment=shipment)
    return updated
