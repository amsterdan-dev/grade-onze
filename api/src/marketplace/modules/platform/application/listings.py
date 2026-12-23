from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import asdict
from typing import Protocol
from uuid import UUID

from ..domain.listings import ListingPage, ListingQuery
from .moderation import OperatorSource, authorize
from .review_proof import challenge, verify
from .stores import AccessDenied
from .team_keys import Authenticator, Context, Owner, Trial


class ListingDesk(OperatorSource, Protocol):
    def issue_listing(
        self, token: str, owner: Owner, trial: Trial, query: ListingQuery
    ) -> None: ...
    def take_listing(self, token: str, owner: Owner, trial_id: UUID) -> Trial | None: ...
    def finish_listing(
        self, token: str, owner: Owner, trial: Trial, counter: int, query: ListingQuery
    ) -> ListingPage | None: ...


SCOPE = "catalog-review-v1"


class Listings:
    def __init__(
        self, transaction: Callable[[], AbstractContextManager[ListingDesk]], device: Authenticator
    ) -> None:
        self.transaction = transaction
        self.device = device

    def begin(self, context: Context, query: ListingQuery) -> tuple[Trial, dict[str, object]]:
        with self.transaction() as desk:
            operator = authorize(desk, context)
            if operator.key is None:
                raise AccessDenied
            trial = challenge(context, operator, SCOPE, asdict(query))
            options = self.device.options(context.host, operator, trial)
            desk.issue_listing(context.token, operator, trial, query)
            return trial, options

    def complete(
        self, context: Context, trial_id: UUID, credential: dict[str, object], query: ListingQuery
    ) -> ListingPage:
        with self.transaction() as desk:
            operator = authorize(desk, context)
            trial = desk.take_listing(context.token, operator, trial_id)
            if trial:
                counter = verify(
                    self.device, context, operator, trial, credential, SCOPE, asdict(query)
                )
                if counter is not None:
                    result = desk.finish_listing(context.token, operator, trial, counter, query)
                    if result is not None:
                        return result
        # Leave the transaction before raising. A rejected proof must stay consumed.
        raise AccessDenied
