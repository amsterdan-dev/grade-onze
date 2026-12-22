"""Store access within a caller-owned database transaction."""

import secrets
from uuid import UUID

from sqlalchemy import Connection, text

from .application.stores import AccessDenied
from .infrastructure.postgres import Postgres, digest


class StoreAccess:
    def __init__(self, postgres: Postgres) -> None:
        self.postgres = postgres

    def resolve(
        self, db: Connection, host: str, credentials: tuple[str, str] | None
    ) -> tuple[UUID, UUID | None]:
        store = self.postgres.within(db, host)
        if credentials is None:
            return store.id, None
        token, csrf = credentials
        session = store.session(token)
        if not secrets.compare_digest(session.csrf.encode(), csrf.encode()):
            raise AccessDenied
        db.execute(
            text("SELECT set_config('app.purchase_session',:proof,true)"),
            {"proof": digest(token)},
        )
        return store.id, session.actor
