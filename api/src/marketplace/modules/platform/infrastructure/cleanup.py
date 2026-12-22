from uuid import UUID

from sqlalchemy import Engine, text


class SessionCleanup:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def stores(self) -> list[UUID]:
        with self.engine.connect() as db:
            return list(db.scalars(text("SELECT store_id FROM active_hosts ORDER BY store_id")))

    def delete_expired(self, store: UUID) -> None:
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout = '5s'"))
            db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(store)})
            db.execute(
                text("""
                DELETE FROM sessions WHERE store_id=:store AND token IN (
                    SELECT token FROM sessions WHERE store_id=:store AND (
                        started <= now()-interval '8 hours'
                        OR last_seen <= now()-interval '30 minutes'
                    ) ORDER BY last_seen LIMIT 250 FOR UPDATE SKIP LOCKED
                )
                """),
                {"store": store},
            )
