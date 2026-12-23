"""Team sales persistence. The campaign coordinator owns the transaction and lock."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from ..domain.team_sales import TeamConflict, TeamLine, TeamSale


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) in ("42501", "23505", "23514", "23503"):
            raise TeamConflict from exc
        raise


def _sale(data: dict[str, Any]) -> TeamSale:
    return TeamSale(
        UUID(data["order_id"]) if data["order_id"] else None,
        UUID(data["member_id"]),
        data["revision"],
        tuple(
            TeamLine(UUID(line["id"]), line["group"], line["unit_cents"], line["cancelled"])
            for line in data["lines"]
        ),
        data["paid"],
        data["blocked"],
        data["can_issue"],
    )


class TeamJournal:
    def __init__(self, db: Connection, shop: UUID, campaign_id: UUID) -> None:
        self.db = db
        self.params = {"shop": shop, "campaign": campaign_id}

    def open(self, member_id: UUID, revision: int, prices: dict[str, int]) -> UUID:
        with _errors():
            result = self.db.scalar(
                text("""
                    SELECT team_open(:shop,:campaign,:member,:revision,CAST(:prices AS jsonb))
                """),
                self.params
                | {"member": member_id, "revision": revision, "prices": json.dumps(prices)},
            )
            if not isinstance(result, UUID):
                raise TeamConflict
            return result

    def facts(self) -> tuple[TeamSale, ...]:
        with _errors():
            rows = self.db.scalars(
                text("SELECT * FROM team_sales_for(:shop,:campaign)"), self.params
            )
            return tuple(_sale(row) for row in rows)

    def expire_due(self, *, closing: bool) -> None:
        with _errors():
            phase = self.db.scalar(text("SELECT team_expire_due(:shop,:campaign)"), self.params)
            if not phase or (closing and phase != "refunding"):
                raise TeamConflict

    def void(self, order: UUID, line: UUID, claim: UUID | None, *, closing: bool) -> None:
        with _errors():
            if (
                self.db.scalar(
                    text("SELECT team_void(:shop,:campaign,:ord,:line,:claim,:closing)"),
                    self.params | {"ord": order, "line": line, "claim": claim, "closing": closing},
                )
                is not True
            ):
                raise TeamConflict
