from uuid import uuid4

import pytest

from ..domain.bench import Conflict, Data, handle


def test_a_batch_is_indivisible_and_a_station_cannot_start_the_same_piece_twice() -> None:
    first, second = str(uuid4()), str(uuid4())
    lot: Data = {
        "order_id": str(uuid4()),
        "revision": 2,
        "state": "authorized",
        "pieces": [{"id": i, "state": "pending", "origin": 2} for i in (first, second)],
    }
    command = {"action": "start", "pieces": [first], "revision": 2, "order_id": lot["order_id"]}
    started = handle(lot, command)
    assert started["pieces"][0]["state"] == "started"
    assert lot["pieces"][0]["state"] == "pending"
    for ids in [[first], [first, second], [second, second], [], [str(uuid4())]]:
        with pytest.raises(Conflict):
            handle(started, command | {"pieces": ids})
    assert started["pieces"][1]["state"] == "pending"
    stopped = handle(
        started, command | {"action": "suspend", "reason": "Mudou a arte", "pieces": []}
    )
    assert stopped["pieces"][0]["state"] == "held"
    with pytest.raises(Conflict):
        handle(stopped, command | {"pieces": [second]})
    with pytest.raises(Conflict):
        handle(stopped, command | {"action": "remake", "cents": 300, "reason": "Já houve corte"})
    fixed = handle(
        stopped,
        command | {"action": "remake", "cents": 300, "reason": "Já houve corte", "confirmed": True},
    )
    assert fixed["pieces"][0]["state"] == "retired"
    assert fixed["pieces"][0]["origin"] == 2
