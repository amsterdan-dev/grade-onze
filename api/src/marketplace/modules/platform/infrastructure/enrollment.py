from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Connection, Engine, text

from ..application.stores import UnknownStore


class PendingOwners:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    @contextmanager
    def _store(self, host: str) -> Iterator[Connection]:
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout='5s'"))
            shop = db.scalar(text("SELECT resolve_active_host(:host)"), {"host": host})
            if shop is None:
                raise UnknownStore
            db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(shop)})
            yield db

    def candidate(self, host: str, proof: bytes) -> bool:
        with self._store(host) as db:
            return (
                db.scalar(
                    text("SELECT owner_candidate(:host,:proof)"),
                    {"host": host, "proof": proof},
                )
                is True
            )

    def activate(self, host: str, proof: bytes, encoded: str) -> bool:
        with self._store(host) as db:
            return (
                db.scalar(
                    text("SELECT enroll_owner(:host,:proof,:encoded)"),
                    {"host": host, "proof": proof, "encoded": encoded},
                )
                is True
            )
