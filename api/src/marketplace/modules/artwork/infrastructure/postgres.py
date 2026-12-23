import json
from uuid import UUID

from sqlalchemy import Connection, text

from ..application.port import Data


class ArtworkJournal:
    def __init__(self, db: Connection, shop: UUID, campaign: UUID) -> None:
        self.db = db
        self.scope = {"shop": shop, "campaign": campaign}

    def context(self, writing: bool) -> Data | None:
        data = self.db.scalar(
            text("SELECT artwork_context(:shop,:campaign,:writing)"),
            self.scope | {"writing": writing},
        )
        return dict(data) if data is not None else None

    def read(self, key: UUID | None = None) -> Data:
        data = self.db.scalar(
            text("SELECT artwork_read(:shop,:campaign,:key)"), self.scope | {"key": key}
        )
        return dict(data or {})

    def record(self, key: UUID, receipt: Data, versions: Data) -> None:
        self.db.execute(
            text("""
        SELECT artwork_record(:shop,:campaign,:key,
            CAST(:receipt AS jsonb),CAST(:data AS jsonb))
        """),
            self.scope | {"key": key, "receipt": json.dumps(receipt), "data": json.dumps(versions)},
        )
