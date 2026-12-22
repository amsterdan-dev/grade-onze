from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, text
from sqlalchemy.engine import RowMapping
from sqlalchemy.exc import DBAPIError

from ..application.purchases import BuyerDenied
from ..domain.purchase import Offer, Receipt, Selection


@contextmanager
def _buyer_errors() -> Iterator[None]:
    try:
        yield
    except DBAPIError as error:
        # Let unexpected 42501 errors surface, including a missing installation grant.
        diagnostic = getattr(error.orig, "diag", None)
        if (
            getattr(error.orig, "sqlstate", None) == "42501"
            and getattr(diagnostic, "constraint_name", None) == "demo_buyer_access"
        ):
            raise BuyerDenied from error
        raise


def _offer(row: RowMapping) -> Offer:
    return Offer(
        row["id"],
        row["sku"],
        row["name"],
        row["revision"],
        row["unit_cents"],
        tuple(row["sizes"]),
    )


def _receipt(row: RowMapping) -> Receipt:
    selection = Selection(
        row["offer_id"], row["sku"], row["revision"], row["size"], row["quantity"]
    )
    return Receipt(
        row["id"], row["operation"], selection, row["name"], row["unit_cents"], row["placed_at"]
    )


class PurchaseRepository:
    def __init__(self, db: Connection, store_id: UUID) -> None:
        self.db = db
        self.store_id = store_id

    def offer(self, offer_id: UUID | None = None) -> Offer | None:
        if offer_id is None:
            result = self.db.execute(
                text("SELECT * FROM demo_offer(:store)"), {"store": self.store_id}
            )
        else:
            result = self.db.execute(
                text("SELECT * FROM demo_product(:store,:product)"),
                {"store": self.store_id, "product": offer_id},
            )
        row = result.mappings().one_or_none()
        return None if row is None else _offer(row)

    def page(self, after: str | None, limit: int) -> list[Offer]:
        result = self.db.execute(
            text("SELECT * FROM demo_products(:store,:after,:limit)"),
            {"store": self.store_id, "after": after, "limit": limit},
        )
        return [_offer(row) for row in result.mappings()]

    def authorize(self, actor: UUID) -> bool:
        allowed = self.db.scalar(
            text("SELECT authorize_demo_buyer(:store,:actor)"),
            {"store": self.store_id, "actor": actor},
        )
        return allowed is True

    def find(self, actor: UUID, operation: UUID) -> Receipt | None:
        with _buyer_errors():
            row = (
                self.db.execute(
                    text("SELECT * FROM demo_receipts(:store,:actor,:operation)"),
                    {"store": self.store_id, "actor": actor, "operation": operation},
                )
                .mappings()
                .one_or_none()
            )
        return _receipt(row) if row is not None else None

    def save(self, actor: UUID, receipt: Receipt) -> Receipt:
        selection = receipt.selection
        with _buyer_errors():
            result = self.db.execute(
                text("""
                    SELECT * FROM save_demo_purchase(:store,:actor,:id,:operation,
                        :offer,:sku,:revision,:size,:quantity,:name,:unit_cents,:placed_at)
                """),
                {
                    "store": self.store_id,
                    "actor": actor,
                    "id": receipt.id,
                    "operation": receipt.operation,
                    "offer": selection.offer_id,
                    "sku": selection.sku,
                    "revision": selection.revision,
                    "size": selection.size,
                    "quantity": selection.quantity,
                    "name": receipt.name,
                    "unit_cents": receipt.unit_cents,
                    "placed_at": receipt.placed_at,
                },
            )
            return _receipt(result.mappings().one())

    def history(self, actor: UUID) -> list[Receipt]:
        with _buyer_errors():
            result = self.db.execute(
                text("SELECT * FROM demo_receipts(:store,:actor,NULL)"),
                {"store": self.store_id, "actor": actor},
            )
            return [_receipt(row) for row in result.mappings()]
