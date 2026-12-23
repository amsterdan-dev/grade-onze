"""Cut authorization applies to a fixed set of identified pieces in one revision."""

from collections import Counter
from copy import deepcopy
from typing import Any
from uuid import uuid4

type Data = dict[str, Any]


class Conflict(Exception):
    pass


def require(condition: object) -> None:
    if not condition:
        raise Conflict


def suspend(lot: Data) -> None:
    lot["state"] = "suspended"
    for piece in lot["pieces"]:
        if piece["state"] in ("started", "finished", "reused"):
            piece["previous"] = piece["state"]
            piece["state"] = "held"


def handle(original: Data, body: Data) -> Data:
    lot = deepcopy(original)
    require(body["order_id"] == lot["order_id"] and body["revision"] == lot["revision"])
    action = body["action"]
    refs = body["pieces"]
    if action == "suspend":
        require(lot["state"] == "authorized" and body.get("reason") and not refs)
        suspend(lot)
        return lot
    selected = [p for p in lot["pieces"] if p["id"] in refs]
    require(selected and len(refs) == len(selected))
    if action in ("start", "finish"):
        require(lot["state"] == "authorized")
        before, after = ("pending", "started") if action == "start" else ("started", "finished")
        for piece in selected:
            require(piece["state"] == before)
            piece["state"] = after
        return lot
    require(action in ("uncut", "reuse", "remake") and lot["state"] == "suspended")
    require(len(selected) == 1 and body.get("confirmed") and body.get("reason"))
    piece = selected[0]
    require(piece["state"] == "held")
    if action == "uncut":
        require(piece["previous"] == "started")
        piece["state"] = "pending"
    else:
        require("cents" in body)
        piece["consumed"] = True
        piece["state"] = "reused" if action == "reuse" else "retired"
    del piece["previous"]
    return lot


def materials(lot: Data) -> dict[str, int]:
    return dict(
        Counter(
            piece["component"]
            for piece in lot["pieces"]
            if piece["state"] != "retired" or piece.get("consumed")
        )
    )


def release(original: Data, body: Data, targets: list[Data], grid: int) -> Data:
    lot = deepcopy(original)
    require(not body["pieces"] and targets)
    if body["action"] == "release":
        require(lot["state"] == "waiting" and not body.get("order_id") and body["revision"] == 0)
        require(body.get("start") and body.get("hours"))
        lot["order_id"] = str(uuid4())
    else:
        require(
            body["action"] == "resume" and lot["state"] == "suspended" and body.get("confirmed")
        )
        require(body["order_id"] == lot["order_id"] and body["revision"] == lot["revision"])
        require(not any(p["state"] == "held" for p in lot["pieces"]))
    lot["revision"] += 1
    lot.update(grid_revision=grid, state="authorized")
    remaining = {(p["line"], p["component"]): p for p in targets}
    require(len(remaining) == len(targets))
    source = {}
    for piece in lot["pieces"]:
        key = (piece["line"], piece["component"])
        target = remaining.get(key)
        if piece["state"] == "reused":
            require(target)
            del remaining[key]
            continue
        if piece["state"] == "pending":
            if target and all(piece[k] == v for k, v in target.items()):
                del remaining[key]
                continue
            piece["state"] = "retired"
        require(piece["state"] == "retired")
        source[key] = piece["id"]
    for key, target in remaining.items():
        lot["pieces"].append(
            target
            | {
                "id": str(uuid4()),
                "origin": lot["revision"],
                "source": source.get(key),
                "state": "pending",
            }
        )
    return lot


def compensable(lot: Data, body: Data) -> bool:
    return bool(
        body.get("confirmed")
        and not body["pieces"]
        and lot["state"] == "suspended"
        and lot["order_id"] == body["order_id"]
        and body["revision"] == lot["revision"]
        and all(
            p["state"] in ("pending", "retired") and not p.get("consumed") for p in lot["pieces"]
        )
    )
