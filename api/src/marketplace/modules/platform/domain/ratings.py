"""Moderate a store score without revealing a customer, order or support case."""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from .moderation import Target

type RatingReason = Literal["duplicate", "invalid", "verified"]
type RatingState = Literal["pending", "published", "held"]
type RatingAction = Literal["publish", "hold"]


class InvalidRating(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Rating:
    id: UUID
    store: Target
    stars: int
    revision: int
    status: RatingState
    reason: RatingReason | None


@dataclass(frozen=True, slots=True)
class RatingDecision:
    target: Rating
    action: RatingAction
    reason: RatingReason

    def __post_init__(self) -> None:
        if self.action == "publish":
            if self.target.status == "published" or self.reason != "verified":
                raise InvalidRating
        elif self.target.status == "held" or self.reason not in {"duplicate", "invalid"}:
            raise InvalidRating


@dataclass(frozen=True, slots=True)
class RatingQuery:
    after: UUID | None
    decision: RatingDecision | None

    def __post_init__(self) -> None:
        if self.after is not None and self.decision is not None:
            raise InvalidRating


@dataclass(frozen=True, slots=True)
class RatingPage:
    items: list[Rating]
    next_after: UUID | None
