from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, Engine, text

from ..application.review import (
    AddressTaken,
    ReviewConflict,
    ReviewDesk,
    ReviewResult,
    ReviewUnavailable,
)
from ..domain.review import Decision, Dossier, Verdict


class ReviewTransactions:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    @contextmanager
    def transaction(self) -> Iterator[ReviewDesk]:
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout = '5s'"))
            yield PostgresReview(db)


class PostgresReview:
    def __init__(self, db: Connection) -> None:
        self.db = db

    def find(self, protocol: UUID) -> Dossier:
        row = self.db.execute(
            text("SELECT * FROM review_dossier(:id)"), {"id": protocol}
        ).one_or_none()
        if row is None:
            raise ReviewUnavailable
        return Dossier(protocol, row.brand, row.address, row.confirmation)

    def save(self, decision: Decision) -> ReviewResult:
        dossier = decision.dossier
        row = self.db.execute(
            text("""
            SELECT * FROM decide_application(:id,:name,:host,:confirmation,:evidence,:verdict)
        """),
            {
                "id": dossier.protocol,
                "name": dossier.name,
                "host": dossier.address,
                "confirmation": dossier.confirmation,
                "evidence": decision.evidence,
                "verdict": decision.verdict.value,
            },
        ).one()
        match row.outcome:
            case "taken":
                raise AddressTaken
            case "stale":
                raise ReviewConflict
            case "approved" if isinstance(row.shop, UUID):
                return ReviewResult(Verdict.APPROVE, row.shop)
            case "declined" if row.shop is None:
                return ReviewResult(Verdict.DECLINE, None)
            case _:
                raise RuntimeError("Retorno de análise desconhecido")
