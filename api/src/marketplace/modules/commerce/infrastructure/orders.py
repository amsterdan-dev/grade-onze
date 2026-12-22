"""The checkout, its replay key and line claims belong to one PostgreSQL transaction."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from ..application.orders import Operation, Order, Review
from ..application.purchases import BuyerDenied
from ..domain.cart import Basket, BasketLine
from ..domain.order import OrderConflict, SoldLine


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except DBAPIError as exc:
        code = getattr(exc.orig, "sqlstate", None)
        if code == "42501":
            raise BuyerDenied from exc
        if code in ("23514", "23505"):
            raise OrderConflict from exc
        raise


def _sale(data: dict[str, Any]) -> Order:
    pieces = tuple(
        BasketLine(
            UUID(item["id"]),
            UUID(item["offer_id"]),
            item["sku"],
            item["name"],
            item["revision"],
            item["unit_cents"],
            item["color"],
            item["size"],
            item["quantity"],
            item["print"],
        )
        for item in data["lines"]
    )
    lines = tuple(
        SoldLine(UUID(item["id"]), item["quantity"], item["net_cents"], item["cancelled"])
        for item in data["lines"]
    )
    review = Review(
        UUID(data["intent"]), data["revision"], data["total_cents"], data["destination"]
    )
    valid = data["valid_until"]
    cart = Basket(
        review.intent,
        review.revision,
        pieces,
        data["delivery"],
        data["coupon"],
        datetime.fromisoformat(valid) if valid else None,
    )
    return Order(
        UUID(data["id"]),
        review,
        cart,
        lines,
        datetime.fromisoformat(data["placed_at"]),
        datetime.fromisoformat(data["expires_at"]),
        data["reservation"],
    )


class OrderRepository:
    def __init__(self, db: Connection, shop: UUID, actor: UUID, office: bool) -> None:
        self.db = db
        self.params: dict[str, Any] = {"shop": shop, "actor": actor, "office": office}

    def now(self) -> datetime:
        value: datetime = self.db.execute(text("SELECT clock_timestamp()")).scalar_one()
        return value

    def _key(self, op: Operation) -> dict[str, Any]:
        return self.params | {
            "action": op.verb,
            "key": op.key,
            "body": json.dumps(asdict(op), default=str, ensure_ascii=False),
        }

    def replay(self, op: Operation) -> UUID | None:
        with _errors():
            result: UUID | None = self.db.scalar(
                text("""
                SELECT order_operation(:shop,:actor,:office,:action,:key,CAST(:body AS jsonb))
            """),
                self._key(op),
            )
            return result

    def remember(self, op: Operation, order_id: UUID) -> None:
        with _errors():
            self.db.execute(
                text("""
                SELECT order_record(:shop,:actor,:office,:action,:key,CAST(:body AS jsonb),:id)
            """),
                self._key(op) | {"id": order_id},
            )

    def confirm(
        self, order_id: UUID, review: Review, cart: Basket, lines: tuple[SoldLine, ...]
    ) -> None:
        details = asdict(cart) | {
            "total_cents": review.total_cents,
            "destination": review.destination,
            "lines": [
                asdict(piece) | {"net_cents": line.net_cents}
                for piece, line in zip(cart.lines, lines, strict=True)
            ],
        }
        with _errors():
            self.db.execute(
                text("""
                SELECT create_direct_order(:shop,:actor,:id,:intent,:revision,
                    CAST(:details AS jsonb),:deadline)
            """),
                self.params
                | {
                    "id": order_id,
                    "intent": review.intent,
                    "revision": review.revision,
                    "details": json.dumps(details, default=str, ensure_ascii=False),
                    "deadline": cart.valid_until,
                },
            )

    def find(
        self,
        *,
        order_id: UUID | None = None,
        intent: UUID | None = None,
        after: UUID | None = None,
        lock: bool = False,
    ) -> list[Order]:
        with _errors():
            rows = self.db.scalars(
                text("""
                SELECT * FROM order_page(:shop,:actor,:office,:id,:intent,:after,:lock)
            """),
                self.params | {"id": order_id, "intent": intent, "after": after, "lock": lock},
            )
            return [_sale(row) for row in rows]

    def cancel(self, order_id: UUID, line_id: UUID, units: int, key: UUID) -> None:
        with _errors():
            self.db.execute(
                text("""
                SELECT cancel_direct_units(:shop,:actor,:id,:line,:units,:operation)
            """),
                self.params | {"id": order_id, "line": line_id, "units": units, "operation": key},
            )
