from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, Engine, text

from ..application.sellers import (
    AddressUnavailable,
    AlreadyVerified,
    Applications,
    ConfirmationInvalid,
    IntakeLimited,
    VerificationLimited,
)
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

    def issue(self, protocol: UUID, suffix: str, proof: bytes) -> str:
        self.db.execute(text("SET LOCAL statement_timeout = '5s'"))
        row = self.db.execute(
            text("SELECT * FROM issue_seller_code(:id,:suffix,:proof)"),
            {"id": protocol, "suffix": suffix, "proof": proof},
        ).one()
        match row.outcome:
            case "accepted" if isinstance(row.recipient, str):
                return row.recipient
            case "verified":
                raise AlreadyVerified
            case "limited":
                raise VerificationLimited
            case "invalid":
                raise ConfirmationInvalid
            case _:
                raise RuntimeError("Resultado de emissão desconhecido")

    def confirm(self, protocol: UUID, suffix: str, proof: bytes) -> bool:
        self.db.execute(text("SET LOCAL statement_timeout = '5s'"))
        return (
            self.db.scalar(
                text("SELECT confirm_seller_contact(:id,:suffix,:proof)"),
                {"id": protocol, "suffix": suffix, "proof": proof},
            )
            is True
        )
