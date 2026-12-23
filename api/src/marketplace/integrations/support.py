"""One transaction for case history, quantity and refund. No store impersonation."""

import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from uuid import UUID

from argon2 import PasswordHasher
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from marketplace.modules.commerce.public import RefundRequest, SoldLine
from marketplace.modules.payments.public import Finance
from marketplace.modules.support.public import Data, Desk, Journal, SupportConflict, SupportDenied


class Access(Journal):
    def inspect(self) -> Data:
        data = self.detail()
        payment = Finance(self.db, self.params["shop"]).read(self.params["ord"])
        for row in data["lines"]:
            sold = SoldLine(
                UUID(row["id"]), row["quantity"], row.pop("net_cents"), row["cancelled"]
            )
            row["next_return_cents"] = (
                sold.cancellation_value(1, payment.available_cents)
                if sold.cancelled + row.pop("shipped") < sold.quantity and payment.status == "paid"
                else None
            )
        data["payment"] = asdict(payment)
        return data

    def change(self, key: UUID, command: Data, detail: Data) -> None:
        finance = Finance(self.db, self.params["shop"])
        order = self.params["ord"]
        action = command["action"]
        if action == "adjust":
            request = RefundRequest(
                command["reason"], command["line_id"], command["quantity"], command["amount_cents"]
            )
            if request.line_id:
                # The central channel cancels one unit at a time. The same line
                # allocator computes the next value in the store and in support.
                row = next((x for x in detail["lines"] if x["id"] == str(request.line_id)), None)
                if (
                    not row
                    or request.quantity != 1
                    or request.amount_cents != row["next_return_cents"]
                ):
                    raise SupportConflict
                self.cancel(request.line_id, request.quantity, key)
            if request.amount_cents:
                finance.adjust(
                    order,
                    key,
                    request.amount_cents,
                    request.reason,
                    request.line_id,
                    request.quantity,
                )
        elif action == "retry":
            finance.retry(order, command["adjustment_id"])
        else:
            finance.simulate(order, action, key, command["adjustment_id"])


class SupportDesk:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.hasher = PasswordHasher()
        self.fallback = self.hasher.hash(secrets.token_urlsafe(32))

    @contextmanager
    def transaction(self) -> Iterator[Desk]:
        try:
            with self.engine.begin() as db:
                db.execute(text("SET LOCAL statement_timeout='5s'"))
                yield Access(db, self.hasher, self.fallback)
        except DBAPIError as exc:
            code = getattr(exc.orig, "sqlstate", None)
            if code == "42501":
                raise SupportDenied from exc
            if code in {"23505", "23514", "40001", "40P01", "55P03"}:
                raise SupportConflict from exc
            raise
