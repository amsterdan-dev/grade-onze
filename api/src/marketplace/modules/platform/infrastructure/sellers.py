from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, Engine, text

from ..application.sellers import AddressUnavailable, Applications, IntakeLimited
from ..application.stores import KeyConflict
from ..domain.seller import Proposal


class SellerApplications:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    @contextmanager
    def transaction(self) -> Iterator[Applications]:
        with self.engine.begin() as db:
            yield Requests(db)


class Requests:
    def __init__(self, db: Connection) -> None:
        self.db = db

    def submit(self, operation: UUID, proposal: Proposal) -> UUID:
        self.db.execute(text("SET LOCAL statement_timeout = '5s'"))
        row = self.db.execute(
            text("SELECT * FROM submit_seller(:operation,:name,:address,:contact)"),
            {
                "operation": operation,
                "name": proposal.name,
                "address": proposal.address,
                "contact": proposal.contact,
            },
        ).one()
        match row.outcome:
            case "accepted" if isinstance(row.receipt, UUID):
                return row.receipt
            case "occupied":
                raise AddressUnavailable
            case "limited":
                raise IntakeLimited
            case "diverged":
                raise KeyConflict
            case _:
                raise RuntimeError("Resposta de cadastro desconhecida")
