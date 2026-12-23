from copy import deepcopy
from uuid import uuid4

import pytest

from ..domain.proofs import (
    ApprovalConflict,
    InvalidTag,
    MissingTag,
    StaleProof,
    check_tag,
    decide,
    preview,
    scope,
)


def test_scopes_never_mix_revisions_with_the_same_number() -> None:
    campaign = uuid4()
    titles = {"blue": "Jogo", "white": "Treino"}
    counts = {"blue": 15, "white": 10}
    board = preview(campaign, 15, "group", titles, counts, {}, {})
    assert len({p["id"] for p in board["proofs"]}) == 2
    values = [scope(board, p) for p in board["proofs"]]
    before = deepcopy(board)
    intent = {"action": "approve", "proofs": values[:1], "grid_revision": 15}
    result = decide(board, intent)
    assert board == before
    assert preview(campaign, 15, "group", titles, counts, {}, result)["proofs"][0]["approved"]
    assert not preview(campaign, 15, "group", titles, counts, {}, result)["proofs"][1]["approved"]
    assert not preview(campaign, 16, "group", titles, counts, {}, result)["proofs"][0]["approved"]
    board["policy"] = "joint"
    for invalid in [values[:1], [values[0]] * 2, [values[0] | {"quantity": 14}, values[1]]]:
        with pytest.raises(ApprovalConflict):
            decide(board, intent | {"proofs": invalid})
    accepted = decide(board, intent | {"proofs": values})
    joint = preview(campaign, 15, "joint", titles, counts, {}, accepted)
    updated = decide(joint, intent | {"action": "publish", "sponsor": "Maré & Sol"})
    revised = preview(campaign, 15, "joint", titles, counts, {}, updated)
    assert not any(p["approved"] for p in revised["proofs"])
    assert revised["proofs"][0]["revision"] == 2
    assert revised["proofs"][0]["back"] != board["proofs"][0]["back"]
    assert "Maré & Sol" in revised["proofs"][0]["description"]


def test_exactly_one_strong_precondition() -> None:
    for value, error in [
        (None, MissingTag),
        ("*", InvalidTag),
        ('"a", "b"', InvalidTag),
        ('W/"a"', StaleProof),
        ('"b"', StaleProof),
    ]:
        with pytest.raises(error):
            check_tag(value, '"a"')
    check_tag('"a"', '"a"')


def test_a_legacy_self_approval_does_not_authorize_a_new_cut() -> None:
    team = uuid4()
    initial = preview(team, 2, "group", {"kit": "Time"}, {"kit": 1}, {}, {})
    item = scope(initial, initial["proofs"][0])
    command = {"action": "approve", "proofs": [item], "grid_revision": 2}
    legacy = decide(initial, command)
    legacy["kit"]["author_is_captain"] = True
    board = preview(team, 2, "group", {"kit": "Time"}, {"kit": 1}, {}, legacy)
    assert not board["proofs"][0]["approved"]
    with pytest.raises(ApprovalConflict):
        decide(board, command)
