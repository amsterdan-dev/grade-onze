import json
from dataclasses import asdict, replace
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Connection, text

from ..application.carts import Product
from ..application.purchases import BuyerDenied, ReusedOperation
from ..domain.cart import Basket, BasketLine, CartConflict, ChangeCart, Color, options
from ..domain.purchase import Offer, OfferChanged
from .postgres import PurchaseRepository, _buyer_errors, _offer


def _document(value: Basket | ChangeCart) -> str:
    return json.dumps(asdict(value), default=str, ensure_ascii=False)


def _basket(row: dict[str, Any]) -> Basket:
    lines = tuple(
        BasketLine(**(entry | {"id": UUID(entry["id"]), "offer_id": UUID(entry["offer_id"])}))
        for entry in row["lines"]
    )
    deadline = row["valid_until"]
    return Basket(
        UUID(row["intent"]),
        row["revision"],
        lines,
        row["delivery"],
        row["coupon"],
        datetime.fromisoformat(deadline) if deadline else None,
    )


class CartRepository:
    """Cart reads, changes and order acceptance share the caller's transaction."""

    def __init__(self, db: Connection, store_id: UUID) -> None:
        self.db = db
        self.store_id = store_id
        self.catalog = PurchaseRepository(db, store_id)

    def products(
        self, q: str | None, color: Color | None, size: str | None, after: str | None
    ) -> list[Product]:
        rows = self.db.execute(
            text("SELECT * FROM cart_shop(:shop,:query,:color,:size,:after)"),
            {"shop": self.store_id, "query": q, "color": color, "size": size, "after": after},
        )
        products = []
        for row in rows.mappings():
            offer = _offer(row)
            variants = tuple(replace(item, sizes=tuple(row[item.color])) for item in options(offer))
            products.append(Product(offer, variants))
        return products

    def now(self) -> datetime:
        result: datetime = self.db.scalar(text("SELECT clock_timestamp()"))
        return result

    def offer(self, offer_id: UUID) -> Offer | None:
        return self.catalog.offer(offer_id)

    def lock(self, actor: UUID) -> Basket:
        if not self.catalog.authorize(actor):
            raise BuyerDenied
        with _buyer_errors():
            row = self.db.scalar(
                text("SELECT cart_lock(:shop,:person,:initial)"),
                {"shop": self.store_id, "person": actor, "initial": uuid4()},
            )
            cart = _basket(row)
            current = cart.refresh(self.now())
            if current is not cart:
                self._write(actor, cart.intent, cart.revision, current)
            return current

    def replay(self, actor: UUID, operation: UUID, command: ChangeCart) -> Basket | None:
        with _buyer_errors():
            record = self.db.scalar(
                text("SELECT cart_replay(:shop,:person,:operation)"),
                {"shop": self.store_id, "person": actor, "operation": operation},
            )
        if record is None:
            return None
        if record["request"] != json.loads(_document(command)):
            raise ReusedOperation
        return _basket(record["result"])

    def _write(self, actor: UUID, intent: UUID, revision: int, result: Basket) -> None:
        with _buyer_errors():
            outcome = self.db.scalar(
                text("SELECT cart_write(:shop,:person,:intent,:revision,CAST(:result AS jsonb))"),
                {
                    "shop": self.store_id,
                    "person": actor,
                    "intent": intent,
                    "revision": revision,
                    "result": _document(result),
                },
            )
        if outcome == "unavailable":
            raise OfferChanged
        if outcome != "saved":
            raise CartConflict

    def save(self, actor: UUID, operation: UUID, command: ChangeCart, result: Basket) -> None:
        self._write(actor, command.intent, command.revision, result)
        with _buyer_errors():
            self.db.execute(
                text("""
                    SELECT cart_record(:shop,:person,:operation,
                        CAST(:command AS jsonb),CAST(:result AS jsonb))
                """),
                {
                    "shop": self.store_id,
                    "person": actor,
                    "operation": operation,
                    "command": _document(command),
                    "result": _document(result),
                },
            )

    def convert(self, actor: UUID, intent: UUID, revision: int) -> Basket:
        """Consume exactly one reviewed cart. Rolling back checkout restores the same intent."""
        current = self.lock(actor)
        current.require(intent, revision)
        if not current.lines:
            raise CartConflict
        # A deterministic order avoids taking offer locks in conflicting cart order.
        offers = {key: self.offer(key) for key in sorted({line.offer_id for line in current.lines})}
        for line in current.lines:
            line.verify(offers[line.offer_id])
        # A lock wait may have crossed the coupon deadline after the first check.
        current.refresh(self.now()).require(intent, revision)
        self._write(actor, intent, revision, Basket.empty(revision + 1))
        return current
