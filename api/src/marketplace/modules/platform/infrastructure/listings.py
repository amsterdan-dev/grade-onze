import json
from dataclasses import asdict
from uuid import UUID

from sqlalchemy import Connection, text

from ..application.stores import AccessDenied
from ..application.team_keys import Owner, Trial
from ..domain.listings import Listing, ListingPage, ListingQuery
from ..domain.moderation import Target
from .postgres import digest


def trial_scope(token: str, owner: Owner, trial_id: UUID) -> dict[str, object]:
    return {
        "sid": digest(token),
        "actor": owner.actor,
        "generation": owner.generation,
        "trial": trial_id,
    }


class ListingOperations:
    def __init__(self, db: Connection) -> None:
        self.db = db
        self._listing: Trial | None = None

    def issue_listing(self, token: str, owner: Owner, trial: Trial, query: ListingQuery) -> None:
        accepted = self.db.scalar(
            text(
                "SELECT issue_listing(:sid,:actor,:generation,:trial,:proof,CAST(:intent AS jsonb))"
            ),
            trial_scope(token, owner, trial.id)
            | {"proof": trial.challenge, "intent": json.dumps(asdict(query), default=str)},
        )
        if not accepted:
            raise AccessDenied

    def take_listing(self, token: str, owner: Owner, trial_id: UUID) -> Trial | None:
        nonce = self.db.scalar(
            text("SELECT challenge FROM take_listing(:sid,:actor,:generation,:trial)"),
            trial_scope(token, owner, trial_id),
        )
        self._listing = Trial(trial_id, nonce, False) if nonce else None
        return self._listing

    def finish_listing(
        self, token: str, owner: Owner, trial: Trial, counter: int, query: ListingQuery
    ) -> ListingPage | None:
        if not owner.key or self._listing != trial:
            return None
        self._listing = None
        result = self.db.scalar(
            text("""SELECT finish_listing(:sid,:actor,:generation,:trial,:identifier,:prior,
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
                Listing(
                    Target(UUID(store["id"]), store["host"], store["name"], store["revision"]),
                    UUID(row["id"]),
                    row["sku"],
                    row["revision"],
                    row["name"],
                    row["unit_cents"],
                    tuple(row["sizes"]),
                    row["held"],
                    row["reason"],
                    UUID(row["receipt"]) if row["receipt"] else None,
                )
            )
        return ListingPage(items, result["next_after"])
