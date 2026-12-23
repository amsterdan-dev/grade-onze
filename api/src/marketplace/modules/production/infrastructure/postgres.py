import json
from uuid import UUID

from sqlalchemy import Connection, text

from ..application.port import Data


class OrderJournal:
    def __init__(self, db: Connection, shop: UUID, campaign: UUID) -> None:
        self.db = db
        self.scope = {"shop": shop, "campaign": campaign}

    def revision(self) -> int:
        value = self.db.execute(
            text("SELECT factory_revision(:shop,:campaign)"), self.scope
        ).scalar_one()
        return int(value)

    def read(self, key: UUID | None = None) -> Data:
        data = self.db.scalar(
            text("SELECT factory_read(:shop,:campaign,:key)"), self.scope | {"key": key}
        )
        return dict(data or {})

    def record(self, key: UUID, request: Data, receipt: Data, lot: Data) -> None:
        self.db.execute(
            text("""
        SELECT factory_record(:shop,:campaign,:key,CAST(:request AS jsonb),
            CAST(:receipt AS jsonb),CAST(:data AS jsonb))
        """),
            self.scope
            | {
                "key": key,
                "request": json.dumps(request),
                "receipt": json.dumps(receipt),
                "data": json.dumps(lot),
            },
        )
