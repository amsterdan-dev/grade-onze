"""The campaign and the reservation commit or roll back on the same connection."""

import json
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from ..domain.capacity import CapacityConflict, Workload


class Calendar:
    def __init__(self, db: Connection, shop: UUID, campaign: UUID) -> None:
        self.db = db
        self.scope = {"shop": shop, "campaign": campaign}

    def _call(self, sql: str, **values: object) -> object:
        try:
            return self.db.scalar(text(sql), self.scope | values)
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) in ("42501", "23514", "23505"):
                raise CapacityConflict from exc
            raise

    def reserve(self, work: Workload) -> None:
        accepted = self._call(
            "SELECT capacity_reserve(:shop,:campaign,:start,:hours,CAST(:materials AS jsonb))",
            start=work.start,
            hours=work.hours,
            materials=json.dumps(work.materials),
        )
        if accepted is not True:
            raise CapacityConflict

    def release(self) -> None:
        if self._call("SELECT capacity_release(:shop,:campaign)") is not True:
            raise CapacityConflict

    def status(self) -> dict[str, Any]:
        result = self._call("SELECT capacity_status(:shop,:campaign)")
        if not isinstance(result, dict):
            raise CapacityConflict
        return result
