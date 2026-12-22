from datetime import UTC, datetime, timedelta

import pytest

from ..domain.stock import Reservation, StockConflict


def test_an_expired_reservation_cannot_be_promised_by_a_delayed_charge() -> None:
    now = datetime(2026, 12, 22, tzinfo=UTC)
    hold = Reservation("reserved", now)
    assert hold.paid(now - timedelta(microseconds=1)).status == "committed"
    assert hold.paid(now).status == "released"
    assert hold.paid(now + timedelta(seconds=1)).status == "released"
    with pytest.raises(StockConflict):
        hold.release(now - timedelta(milliseconds=1))


def test_captured_or_released_units_cannot_be_allocated_twice() -> None:
    now = datetime(2026, 12, 22, tzinfo=UTC)
    for status in ("committed", "released"):
        hold = Reservation(status, now)
        assert hold.paid(now) == hold
