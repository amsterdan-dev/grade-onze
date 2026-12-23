"""A workbench processes whole units, including every physical kit component."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from marketplace.modules.inventory.domain.capacity import CapacityConflict, Workload

start = datetime(2091, 5, 15, 11, tzinfo=UTC)


@pytest.mark.parametrize(("pieces", "per_hour"), [(12, 6), (8, 4), (9, 5), (19, 10), (20, 10)])
def test_hourly_load_is_always_rounded_up(pieces: int, per_hour: int) -> None:
    work = Workload(start, 2, {"blue": pieces})
    assert work.units == pieces
    assert work.per_hour == per_hour
    assert work.start.isoformat() == "2091-05-15T08:00:00-03:00"


def test_a_kit_uses_material_and_time_for_each_component() -> None:
    kit = Workload(start, 3, {"blue": 9, "green": 1, "shorts": 10, "socks": 10})
    assert kit.units == 30
    assert kit.per_hour == 10
    assert Workload(start, 72, {"white": 1}).per_hour == 1


@pytest.mark.parametrize(
    ("when", "hours", "materials"),
    [
        (datetime(1, 1, 1, tzinfo=UTC), 1, {"blue": 1}),
        (datetime(9999, 12, 31, 23, tzinfo=UTC), 1, {"blue": 1}),
        (datetime(9999, 12, 30, tzinfo=UTC), 72, {"blue": 1}),
        (start.replace(tzinfo=None), 1, {"blue": 1}),
        (start + timedelta(minutes=1), 1, {"blue": 1}),
        (start + timedelta(microseconds=1), 1, {"blue": 1}),
        (start, 0, {"blue": 1}),
        (start, True, {"blue": 1}),
        (start, 73, {"blue": 1}),
        (start, 1, {}),
        (start, 1, {"blue": 0}),
        (start, 1, {"blue": -1}),
        (start, 1, {"blue": True}),
        (start, 1, {"blue": 1.5}),
        (start, 1, {"blue": 4, "red": 1}),
        (start, 2, {"white": 21}),
    ],
)
def test_invalid_work_cannot_reach_a_reservation(
    when: datetime, hours: int, materials: dict[str, Any]
) -> None:
    with pytest.raises(CapacityConflict):
        Workload(when, hours, materials)
