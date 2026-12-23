from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import asdict
from typing import Protocol
from uuid import UUID

from ..domain.ratings import RatingPage, RatingQuery
from .moderation import OperatorSource, authorize
from .review_proof import challenge, verify
from .stores import AccessDenied, UnknownStore
from .team_keys import Authenticator, Context, Owner, Trial


class RatingDesk(OperatorSource, Protocol):
    def public_scores(self, host: str) -> tuple[int, int] | None: ...
    def issue_rating(self, token: str, owner: Owner, trial: Trial, query: RatingQuery) -> None: ...
    def take_rating(self, token: str, owner: Owner, trial_id: UUID) -> Trial | None: ...
    def finish_rating(
        self, token: str, owner: Owner, trial: Trial, counter: int, query: RatingQuery
    ) -> RatingPage | None: ...


SCOPE = "rating-review-v1"


class Ratings:
    def __init__(
        self, transaction: Callable[[], AbstractContextManager[RatingDesk]], device: Authenticator
    ) -> None:
        self.transaction = transaction
        self.device = device

    def summary(self, host: str) -> tuple[int, int]:
        with self.transaction() as desk:
            value = desk.public_scores(host)
            if value is None:
                raise UnknownStore
            return value

    def begin(self, context: Context, query: RatingQuery) -> tuple[Trial, dict[str, object]]:
        with self.transaction() as desk:
            operator = authorize(desk, context)
            if operator.key is None:
                raise AccessDenied
            trial = challenge(context, operator, SCOPE, asdict(query))
            options = self.device.options(context.host, operator, trial)
            desk.issue_rating(context.token, operator, trial, query)
            return trial, options

    def complete(
        self, context: Context, trial_id: UUID, credential: dict[str, object], query: RatingQuery
    ) -> RatingPage:
        with self.transaction() as desk:
            operator = authorize(desk, context)
            trial = desk.take_rating(context.token, operator, trial_id)
            if trial:
                counter = verify(
                    self.device, context, operator, trial, credential, SCOPE, asdict(query)
                )
                if counter is not None:
                    result = desk.finish_rating(context.token, operator, trial, counter, query)
                    if result is not None:
                        return result
        # Leave the transaction before raising. A rejected proof must stay consumed.
        raise AccessDenied
