from uuid import UUID

from sqlalchemy import Connection, text


class Allocations:
    def __init__(self, db: Connection, store_id: UUID) -> None:
        self.db = db
        self.store_id = store_id

    def allocate(self, actor: UUID, order_id: UUID) -> bool:
        granted = self.db.scalar(
            text("SELECT stock_reserve(:shop,:person,:ord)"),
            {"shop": self.store_id, "person": actor, "ord": order_id},
        )
        return granted is True
