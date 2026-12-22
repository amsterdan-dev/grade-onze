"""Availability is consumed at reservation, never again on a successful charge."""

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal


class StockConflict(Exception):
    pass


type StockStatus = Literal["reserved", "committed", "released"]


@dataclass(frozen=True, slots=True)
class Reservation:
    status: StockStatus
    expires_at: datetime

    def paid(self, now: datetime) -> Reservation:
        if self.status != "reserved":
            return self
        if self.expires_at <= now:
            return self.release(now)
        return replace(self, status="committed")

    def release(self, now: datetime, *, confirmed: bool = False) -> Reservation:
        if self.status == "released":
            return self
        if self.status != "reserved" or (now < self.expires_at and not confirmed):
            raise StockConflict
        return replace(self, status="released")
