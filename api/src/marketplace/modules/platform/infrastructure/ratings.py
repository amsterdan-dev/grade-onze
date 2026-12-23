import json
from dataclasses import asdict
from uuid import UUID

from sqlalchemy import Connection, text

from ..application.stores import AccessDenied
from ..application.team_keys import Owner, Trial
from ..domain.moderation import Target
from ..domain.ratings import Rating, RatingPage, RatingQuery
from .listings import trial_scope


class RatingOperations:
    db: Connection
    _rating: Trial | None = None

    def public_scores(self, host: str) -> tuple[int, int] | None:
        row = self.db.execute(
            text("SELECT * FROM public_scores(:host)"), {"host": host}
        ).one_or_none()
        return (row.count_votes, row.stars_total) if row else None

    def issue_rating(self, token: str, owner: Owner, trial: Trial, query: RatingQuery) -> None:
        accepted = self.db.scalar(
            text(
                "SELECT issue_rating(:sid,:actor,:generation,:trial,:proof,CAST(:intent AS jsonb))"
            ),
            trial_scope(token, owner, trial.id)
            | {"proof": trial.challenge, "intent": json.dumps(asdict(query), default=str)},
        )
        if not accepted:
            raise AccessDenied

    def take_rating(self, token: str, owner: Owner, trial_id: UUID) -> Trial | None:
        nonce = self.db.scalar(
            text("SELECT challenge FROM take_rating(:sid,:actor,:generation,:trial)"),
            trial_scope(token, owner, trial_id),
        )
        self._rating = Trial(trial_id, nonce, False) if nonce else None
        return self._rating

    def finish_rating(
        self, token: str, owner: Owner, trial: Trial, counter: int, query: RatingQuery
    ) -> RatingPage | None:
        if not owner.key or self._rating != trial:
            return None
        self._rating = None
        result = self.db.scalar(
            text("""SELECT finish_rating(:sid,:actor,:generation,:trial,:identifier,:prior,
                :observed,CAST(:intent AS jsonb))"""),
            trial_scope(token, owner, trial.id)
            | {
                "identifier": owner.key.credential,
                "prior": owner.key.counter,
                "observed": counter,
                "intent": json.dumps(asdict(query), default=str),
            },
        )
        if result is None:
            return None
        items = []
        for row in result["items"]:
            store = row["store"]
            items.append(
                Rating(
                    UUID(row["id"]),
                    Target(UUID(store["id"]), store["host"], store["name"], store["revision"]),
                    row["stars"],
                    row["revision"],
                    row["status"],
                    row["reason"],
                )
            )
        return RatingPage(items, UUID(result["next_after"]) if result["next_after"] else None)
