from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Connection, Engine, text

from ..application.stores import UnknownStore


class PendingInvitations:
    candidate_query: str
    activation_query: str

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
                    text(self.candidate_query),
                    {"host": host, "proof": proof},
                )
                is True
            )

    def activate(self, host: str, proof: bytes, encoded: str) -> bool:
        with self._store(host) as db:
            return (
                db.scalar(
                    text(self.activation_query),
                    {"host": host, "proof": proof, "encoded": encoded},
                )
                is True
            )


class PendingOwners(PendingInvitations):
    candidate_query = "SELECT owner_candidate(:host,:proof)"
    activation_query = "SELECT enroll_owner(:host,:proof,:encoded)"


class PendingTeam(PendingInvitations):
    candidate_query = "SELECT team_candidate(:host,:proof)"
    activation_query = "SELECT enroll_team(:host,:proof,:encoded)"
