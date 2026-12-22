from collections.abc import Callable, Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, Engine, text

from marketplace.modules.commerce.public import CatalogDesk, CatalogJournal, Identity
from marketplace.modules.platform.public import StoreAccess


class StoreCatalog:
    def __init__(
        self,
        engine: Engine,
        stores: StoreAccess,
        repository: Callable[[Connection, UUID], CatalogJournal],
    ) -> None:
        self.engine = engine
        self.stores = stores
        self.repository = repository

    @contextmanager
    def transaction(self, host: str, identity: Identity) -> Iterator[CatalogDesk]:
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout='5s'"))
            store, actor = self.stores.resolve(db, host, (identity.token, identity.csrf))
            if actor is None:
                raise RuntimeError("Authenticated store access required")
            yield CatalogDesk(self.repository(db, store), actor)
