from collections.abc import Callable, Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, Engine, text

from marketplace.modules.commerce.public import Checkout, Identity, Journal
from marketplace.modules.platform.public import StoreAccess


class StorePurchases:
    def __init__(
        self, engine: Engine, stores: StoreAccess, repository: Callable[[Connection, UUID], Journal]
    ) -> None:
        self.engine = engine
        self.stores = stores
        self.repository = repository

    @contextmanager
    def transaction(self, host: str, identity: Identity | None) -> Iterator[Checkout]:
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout='5s'"))
            credentials = (identity.token, identity.csrf) if identity else None
            store, actor = self.stores.resolve(db, host, credentials)
            yield Checkout(self.repository(db, store), actor)
