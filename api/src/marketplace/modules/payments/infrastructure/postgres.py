from uuid import UUID

from sqlalchemy import Connection, text

from marketplace.observability import signals

from ..application.finance import Book, Notice
from ..domain.ledger import Adjustment, Balance, FinanceConflict, Refund


class Postgres:
    """The caller owns the transaction and selects a store before entering the module."""

    def __init__(self, db: Connection, store: UUID) -> None:
        self.db = db
        self.store = store

    def _execute(self, sql: str, order: UUID, **args: object) -> None:
        params = {"shop": self.store, "order_id": order, **args}
        if self.db.scalar(text(sql), params) is not True:
            raise FinanceConflict

    def read(self, order: UUID) -> Book:
        data = self.db.scalar(
            text("SELECT payment_read(:shop,:order_id)"), {"shop": self.store, "order_id": order}
        )
        if not isinstance(data, dict):
            raise FinanceConflict
        return Book(
            account=UUID(data["account"]),
            order_id=order,
            attempt_id=UUID(data["attempt_id"]),
            status=data["status"],
            balance=Balance(**data["balance"]),
            adjustments=tuple(
                Adjustment(
                    UUID(row["id"]),
                    row["reason"],
                    UUID(row["line"]) if row["line"] else None,
                    row["quantity"],
                    row["amount"],
                    UUID(row["attempt"]),
                    row["status"],
                )
                for row in data["adjustments"]
            ),
        )

    def open(self, order: UUID, amount: int, actor: UUID) -> None:
        self._execute(
            "SELECT payment_open(:shop,:order_id,:amount,:actor)",
            order,
            amount=amount,
            actor=actor,
        )

    def reserve(self, order: UUID, request: Refund) -> None:
        self._execute(
            "SELECT payment_adjust(:shop,:order_id,:claim,:amount,:reason,:line,:qty)",
            order,
            claim=request.id,
            amount=request.amount_cents,
            reason=request.reason,
            line=request.line_id,
            qty=request.quantity,
        )

    def retry(self, order: UUID, claim: UUID) -> None:
        self._execute("SELECT payment_retry(:shop,:order_id,:claim)", order, claim=claim)

    def suspend(self, order: UUID, security: bool) -> None:
        self._execute("SELECT payment_suspend(:shop,:order_id,:security)", order, security=security)

    def apply(self, order: UUID, adjustment: UUID | None, notice: Notice) -> None:
        with signals.attempt("notice", reference=notice.attempt_id):
            self._execute(
                "SELECT payment_simulate(:shop,:order_id,:action,:event,:claim,"
                ":attempt,:movement,:amt)",
                order,
                action=notice.action,
                event=notice.event_id,
                claim=adjustment,
                attempt=notice.attempt_id,
                movement=notice.movement_id,
                amt=notice.amount,
            )
