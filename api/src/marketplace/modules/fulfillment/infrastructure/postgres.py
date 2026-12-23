import json
from uuid import UUID

from sqlalchemy import Connection, text

from ..domain.shipping import Document


class DispatchJournal:
    def __init__(self, db: Connection, shop: UUID, kind: str, ref: UUID) -> None:
        self.db = db
        self.scope = {"shop": shop, "kind": kind, "ref": ref}

    def snapshot(self) -> Document:
        result: Document = self.db.execute(
            text("SELECT fulfillment_scope(:shop,:kind,:ref)"), self.scope
        ).scalar_one()
        return result

    def record(self, key: UUID, digest: str, event: Document, pieces: list[Document]) -> None:
        self.db.execute(
            text("""
            SELECT fulfillment_record(:shop,:kind,:ref,:key,:digest,
                CAST(:event AS jsonb),CAST(:pieces AS jsonb))
        """),
            self.scope
            | {
                "key": key,
                "digest": digest,
                "event": json.dumps(event),
                "pieces": json.dumps(pieces),
            },
        )
