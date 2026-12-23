"""A moderator can hold, reconsider or publish, with an explicit reason."""

from dataclasses import replace
from uuid import UUID

import pytest

from marketplace.modules.platform.domain.moderation import Target
from marketplace.modules.platform.domain.ratings import (
    InvalidRating,
    Rating,
    RatingDecision,
    RatingQuery,
)

store = Target(UUID(int=1), "aurora.localhost", "Aurora", 3)
pending = Rating(UUID(int=2), store, 4, 1, "pending", None)


def test_the_allowed_reason_depends_on_the_requested_action() -> None:
    held = replace(pending, status="held", revision=2, reason="duplicate")
    published = replace(pending, status="published", revision=3, reason="verified")
    assert RatingDecision(held, "publish", "verified").target == held
    assert RatingDecision(published, "hold", "invalid").target == published
    with pytest.raises(InvalidRating):
        RatingDecision(pending, "publish", "duplicate")
    with pytest.raises(InvalidRating):
        RatingDecision(pending, "hold", "verified")
    with pytest.raises(InvalidRating):
        RatingDecision(held, "hold", "invalid")
    with pytest.raises(InvalidRating):
        RatingDecision(published, "publish", "verified")


def test_pagination_is_not_a_moderation_decision() -> None:
    assert RatingQuery(pending.id, None).decision is None
    decision = RatingDecision(pending, "hold", "duplicate")
    with pytest.raises(InvalidRating):
        RatingQuery(pending.id, decision)
