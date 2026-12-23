from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from marketplace.modules.fulfillment.public import DeliveryConflict, DeliveryDenied, DispatchJournal
from marketplace.modules.platform.public import StoreAccess


class StoreDelivery:
    def __init__(self, engine: Engine, access: StoreAccess) -> None:
        self.engine = engine
        self.access = access

    @contextmanager
    def transaction(
        self, user: tuple[str, str, str], kind: str, ref: UUID
    ) -> Iterator[DispatchJournal]:
        host, token, csrf = user
        try:
            with self.engine.begin() as db:
                db.execute(text("SET LOCAL statement_timeout='5s'"))
                shop, actor = self.access.resolve(db, host, (token, csrf))
                if not actor:
                    raise DeliveryDenied
                yield DispatchJournal(db, shop, kind, ref)
        except DBAPIError as exc:
            code = getattr(exc.orig, "sqlstate", None)
            if code == "42501":
                raise DeliveryDenied from exc
            if code in ("23505", "23514", "40001", "40P01", "55P03"):
                raise DeliveryConflict from exc
            raise
