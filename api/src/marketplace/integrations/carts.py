from collections.abc import Callable, Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, Engine, text

from marketplace.modules.commerce.public import CartDesk, CartJournal, Identity, Product
from marketplace.modules.platform.public import StoreAccess


class StoreCarts:
    def __init__(
        self,
        engine: Engine,
        stores: StoreAccess,
        repository: Callable[[Connection, UUID], CartJournal],
    ) -> None:
        self.engine = engine
        self.stores = stores
        self.repository = repository

    def shelf(
        self, host: str, query: str | None, after: str | None
    ) -> tuple[str, list[Product]] | None:
        # Never switch tenant inside a transaction or reuse a visitor's session.
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout='5s'"))
            active = self.stores.public_store(db, host)
            if active is None:
                return None
            store, name = active
            return name, self.repository(db, store).products(query, None, None, after)

    @contextmanager
    def transaction(self, host: str, identity: Identity | None) -> Iterator[CartDesk]:
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout='5s'"))
            credentials = (identity.token, identity.csrf) if identity else None
            store, actor = self.stores.resolve(db, host, credentials)
            yield CartDesk(self.repository(db, store), actor)
