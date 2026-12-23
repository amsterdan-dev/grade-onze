"""The SQL view rechecks store membership and reads each sale in the same snapshot."""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, text

from ..application.settlements import (
    Position,
    SettlementInstruction,
    SettlementReceipt,
    SettlementReport,
    report,
)
from ..domain.ledger import Balance, FinanceConflict
from ..domain.payouts import SettlementMovement


def _position(row: dict[str, Any]) -> Position:
    return Position(
        UUID(row["order"]),
        row["source"],
        row["revision"],
        Balance(**row["balance"]),
        row["transferred"],
        row["delivered"],
        row["blocked"],
        row["mismatch"],
        row["publisher"],
        tuple(
            SettlementMovement(
                UUID(m["reference"]),
                datetime.fromisoformat(m["at"]),
                m["kind"],
                m["cents"],
                UUID(m["actor"]) if m["actor"] else None,
            )
            for m in row["movements"]
        ),
        cancelled_shipping=row.get("cancelled_shipping"),
    )


class PayoutJournal:
    def __init__(self, db: Connection, shop: UUID) -> None:
        self.db = db
        self.shop = shop

    def read(self, day: date) -> SettlementReport:
        rows = self.db.scalars(
            text("SELECT * FROM settlement_view(:shop,:day)"), {"shop": self.shop, "day": day}
        )
        return report(day, tuple(_position(row) for row in rows))

    def record(self, order: UUID, key: UUID, event: SettlementInstruction) -> SettlementReceipt:
        replay = self.db.scalar(
            text("""
            SELECT settlement_event(:shop,:ord,:key,:action,:amount,:revision)
        """),
            {
                "shop": self.shop,
                "ord": order,
                "key": key,
                "action": event.action,
                "amount": event.amount_cents,
                "revision": event.revision,
            },
        )
        if type(replay) is not bool:
            raise FinanceConflict
        return SettlementReceipt(order, key, event.action, event.amount_cents, replay)
