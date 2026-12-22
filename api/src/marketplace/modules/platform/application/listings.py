import json
import secrets
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import asdict
from hashlib import sha256
from typing import Protocol
from uuid import UUID, uuid4

from ..domain.listings import ListingPage, ListingQuery
from .moderation import OperatorSource, authorize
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


def binding(context: Context, operator: Owner, query: ListingQuery) -> bytes:
    scope = [
        "catalog-review-v1",
        context.host,
        context.origin,
        context.token,
        str(operator.actor),
        operator.generation,
        asdict(query),
    ]
    return sha256(
        json.dumps(scope, default=str, sort_keys=True, separators=(",", ":")).encode()
    ).digest()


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
            trial = Trial(
                uuid4(), secrets.token_bytes(32) + binding(context, operator, query), False
            )
            options = self.device.options(context.host, operator, trial)
            desk.issue_listing(context.token, operator, trial, query)
            return trial, options

    def complete(
        self, context: Context, trial_id: UUID, credential: dict[str, object], query: ListingQuery
    ) -> ListingPage:
        with self.transaction() as desk:
            operator = authorize(desk, context)
            trial = desk.take_listing(context.token, operator, trial_id)
            if (
                trial
                and not trial.register
                and operator.key
                and secrets.compare_digest(trial.challenge[32:], binding(context, operator, query))
            ):
                answer = self.device.verify(context, operator, trial, credential)
                if answer and answer.credential == operator.key.credential:
                    result = desk.finish_listing(
                        context.token, operator, trial, answer.counter, query
                    )
                    if result is not None:
                        return result
        # Leave the transaction before raising. A rejected proof must stay consumed.
        raise AccessDenied
