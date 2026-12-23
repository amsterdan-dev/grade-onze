"""One accepted membership buys one unit in each selected group."""

from dataclasses import dataclass, replace
from uuid import UUID, uuid5

from .order import OrderConflict


class TeamConflict(OrderConflict):
    """The proposed operation does not belong to this membership or sale."""


@dataclass(frozen=True, slots=True)
class TeamLine:
    id: UUID
    group: str
    unit_cents: int | None
    cancelled: bool


@dataclass(frozen=True, slots=True)
class Compensation:
    id: UUID
    line_id: UUID
    cents: int


@dataclass(frozen=True, slots=True)
class TeamSale:
    order_id: UUID | None
    member_id: UUID
    revision: int
    lines: tuple[TeamLine, ...]
    paid: bool
    blocked: bool
    can_issue: bool = False

    @property
    def active(self) -> tuple[TeamLine, ...]:
        return tuple(line for line in self.lines if self.paid and not line.cancelled)

    def adjust(self, cents: int, line_id: UUID | None) -> TeamSale:
        if not self.paid or not self.order_id or type(cents) is not int or cents <= 0:
            raise TeamConflict
        if line_id is None:
            return replace(self, blocked=True)
        chosen = next((line for line in self.active if line.id == line_id), None)
        if not chosen or chosen.unit_cents != cents:
            raise TeamConflict
        return replace(
            self,
            lines=tuple(
                replace(line, cancelled=True) if line.id == line_id else line for line in self.lines
            ),
            blocked=True,
        )

    def compensation(self, available_cents: int) -> tuple[Compensation, ...]:
        """Apply remaining credit in proposal order after any prior refunds or discounts."""
        if not self.order_id or available_cents < 0:
            raise TeamConflict
        claims: list[Compensation] = []
        remaining = available_cents
        for line in self.active:
            if not remaining:
                break
            if not line.unit_cents:
                raise TeamConflict
            amount = min(remaining, line.unit_cents)
            claim = uuid5(self.order_id, f"joint-refund/{line.id}")
            claims.append(Compensation(claim, line.id, amount))
            remaining -= amount
        if remaining:
            raise TeamConflict
        return tuple(claims)
