"""One bench per shop. A calendar hour consumes whole physical units."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone

SAO_PAULO = timezone(timedelta(hours=-3))
MATERIALS = frozenset({"blue", "white", "green", "shorts", "socks"})
PER_HOUR = 10


class CapacityConflict(Exception):
    """The store cannot commit this entire production run."""


@dataclass(frozen=True, slots=True)
class Workload:
    start: datetime
    hours: int
    materials: dict[str, int]

    def __post_init__(self) -> None:
        if self.start.utcoffset() is None:
            raise CapacityConflict
        if type(self.hours) is not int or not 1 <= self.hours <= 72:
            raise CapacityConflict
        try:
            local = self.start.astimezone(SAO_PAULO)
            # Both ends must fit the shop calendar and the UTC database clock.
            (local + timedelta(hours=self.hours)).astimezone(UTC)
        except OverflowError as exc:
            raise CapacityConflict from exc
        if local.minute or local.second or local.microsecond:
            raise CapacityConflict
        object.__setattr__(self, "start", local)
        if not self.materials or self.materials.keys() - MATERIALS:
            raise CapacityConflict
        if any(type(count) is not int or count <= 0 for count in self.materials.values()):
            raise CapacityConflict
        if self.per_hour > PER_HOUR:
            raise CapacityConflict

    @property
    def units(self) -> int:
        return sum(self.materials.values())

    @property
    def per_hour(self) -> int:
        return (self.units + self.hours - 1) // self.hours
