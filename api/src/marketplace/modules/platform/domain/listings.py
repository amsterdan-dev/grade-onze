from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from .moderation import Target

type Measure = Literal["hold", "release"]
type Cause = Literal["identity", "description", "resolved"]


class InvalidDecision(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Listing:
    """What was offered publicly. Drafts and buyer identities are outside this boundary."""

    store: Target
    id: UUID
    sku: str
    revision: int
    name: str
    unit_cents: int
    sizes: tuple[str, ...]
    held: bool
    reason: Cause | None
    receipt: UUID | None


@dataclass(frozen=True, slots=True)
class Decision:
    action: Measure
    reason: Cause
    target: Listing

    def __post_init__(self) -> None:
        if self.target.held:
            if self.action != "release" or self.reason != "resolved":
                raise InvalidDecision
            if not self.target.receipt or self.target.reason not in ("identity", "description"):
                raise InvalidDecision
        elif (
            self.action != "hold"
            or self.reason not in ("identity", "description")
            or self.target.receipt is not None
            or self.target.reason is not None
        ):
            raise InvalidDecision


@dataclass(frozen=True, slots=True)
class ListingQuery:
    after: str | None
    decision: Decision | None

    def __post_init__(self) -> None:
        if self.decision and self.after is not None:
            raise InvalidDecision


@dataclass(frozen=True, slots=True)
class ListingPage:
    items: list[Listing]
    next_after: str | None
