"""An acceptance identifies a proof, its revision and all obligations it covers."""

import json
import re
from copy import deepcopy
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid5

from .render import PALETTE, panel

type Data = dict[str, Any]


class ApprovalConflict(Exception):
    pass


class StaleProof(Exception):
    pass


class MissingTag(Exception):
    pass


class InvalidTag(Exception):
    pass


def digest(data: object) -> str:
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def tag(board: Data) -> str:
    return f'"art-{digest(board)}"'


def check_tag(value: str | None, expected: str) -> None:
    if value is None:
        raise MissingTag
    if not re.fullmatch(r'(?:W/)?"[!#-~]*"', value):
        raise InvalidTag
    if value != expected:
        raise StaleProof


def preview(
    campaign: UUID,
    grid: int,
    policy: str,
    titles: dict[str, str],
    counts: dict[str, int],
    sizes: Data,
    versions: Data,
) -> Data:
    proofs = []
    joint_conflict = policy == "joint" and any(
        versions.get(group, {}).get("author_is_captain", False) for group in titles
    )
    for group, title in sorted(titles.items()):
        key = str(uuid5(campaign, "artwork/" + group))
        saved = versions.get(group, {})
        self_authored = saved.get("author_is_captain", False)
        revision = saved.get("revision", 1)
        sponsor = saved.get("sponsor", "Grade Onze")
        identity = f"{key[:8]} · ARTE {revision} · GRADE {grid}"
        description = (
            f"{title}. Prova {key}, arte {revision}, grade {grid}. "
            f"{counts[group]} unidades. Camisa {PALETTE[group][2]}, gola e punhos contrastantes, "
            f"faixa diagonal discreta. Frente com o patrocinador {sponsor} ao centro. "
            "Costas com NOME sobre o número 10 como amostra. A estampa final segue a inscrição."
        )
        proofs.append(
            {
                "id": key,
                "group": group,
                "title": title,
                "revision": revision,
                "grid_revision": grid,
                "sponsor": sponsor,
                "description": description,
                "description_sponsor": sponsor,
                "description_proof_id": key,
                "description_revision": revision,
                "description_grid_revision": grid,
                "front": panel(group, sponsor, title, identity, False),
                "back": panel(group, sponsor, title, identity, True),
                "author_is_captain": self_authored,
                "approved": not (self_authored or joint_conflict)
                and saved.get("accepted") == [grid, counts[group], key, revision],
            }
        )
    return {
        "campaign_id": str(campaign),
        "grid_revision": grid,
        "policy": policy,
        "counts": counts,
        "sizes": sizes,
        "proofs": proofs,
    }


def scope(board: Data, proof: Data) -> Data:
    return {key: proof[key] for key in ("id", "group", "revision")} | {
        "quantity": board["counts"][proof["group"]]
    }


def decide(board: Data, command: Data) -> Data:
    requested = command["proofs"]
    grid = board["grid_revision"]
    grouped = {p["group"]: p for p in board["proofs"]}
    groups = {item["group"] for item in requested}
    if (
        not groups
        or len(groups) != len(requested)
        or grid != command["grid_revision"]
        or any(
            item["group"] not in grouped or item != scope(board, grouped[item["group"]])
            for item in requested
        )
    ):
        raise ApprovalConflict
    publish = command["action"] == "publish"
    joint = board["policy"] == "joint"
    sponsor = command.get("sponsor")
    if publish:
        target = grouped[requested[0]["group"]]
        if (
            len(groups) != 1
            or not sponsor
            or (sponsor == target["sponsor"] and not target["author_is_captain"])
        ):
            raise ApprovalConflict
    elif (
        command["action"] != "approve"
        or sponsor
        or (groups != grouped.keys() if joint else len(groups) != 1)
        or any(grouped[g]["author_is_captain"] for g in groups)
        or any(grouped[g]["approved"] or not board["counts"][g] for g in groups)
    ):
        raise ApprovalConflict
    versions: Data = {}
    for group, proof in grouped.items():
        new = publish and group in groups
        update = deepcopy({k: proof[k] for k in ("sponsor", "revision", "id")})
        if new:
            update.update(sponsor=sponsor, revision=proof["revision"] + 1)
        if (proof["approved"] and not (publish and (joint or new))) or (
            not publish and group in groups
        ):
            update["accepted"] = [grid, board["counts"][group], proof["id"], proof["revision"]]
        versions[group] = update
    return versions
