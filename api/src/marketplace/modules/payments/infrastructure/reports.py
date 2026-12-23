"""Only a freshly authorized statement can become an export."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Connection, text

from ..application.reports import ExtraCost, OverdueLot, SalesReport
from ..domain.ledger import FinanceConflict
from ..domain.payouts import SettlementMovement
from ..domain.reports import Period, sales_line, summarize


class SalesJournal:
    def __init__(self, db: Connection, shop: UUID) -> None:
        self.db = db
        self.shop = shop

    def read(
        self, host: str, period: Period, key: UUID | None, expected: str | None
    ) -> SalesReport:
        facts = self.db.scalar(
            text("SELECT sales_report(:shop,:start,:end,:cost,:key,:revision)"),
            {
                "shop": self.shop,
                "start": period.start,
                "end": period.end,
                "cost": period.cost_per_order_cents,
                "key": key,
                "revision": expected,
            },
        )
        if not isinstance(facts, dict) or UUID(facts["shop"]) != self.shop:
            raise FinanceConflict
        rows = tuple(
            sales_line(
                period,
                UUID(order["order"]),
                order["source"],
                tuple(
                    SettlementMovement(
                        UUID(m["reference"]),
                        datetime.fromisoformat(m["at"]),
                        m["kind"],
                        m["cents"],
                    )
                    for m in order["movements"]
                ),
            )
            for order in facts["orders"]
        )
        extra = tuple(
            ExtraCost(
                UUID(row["reference"]),
                row["source"],
                row["action"],
                row["reason"],
                datetime.fromisoformat(row["at"]),
                row["cost_cents"],
            )
            for row in facts["extras"]
        )
        overdue = tuple(
            OverdueLot(
                UUID(row["campaign_id"]),
                UUID(row["order_id"]),
                datetime.fromisoformat(row["due_at"]),
                row["remaining"],
            )
            for row in facts["overdue"]
        )
        return SalesReport(
            host,
            period.start,
            period.end,
            "BRL",
            period.cost_per_order_cents,
            facts["revision"],
            summarize(period, rows, tuple(row.cost_cents for row in extra)),
            rows,
            extra,
            overdue,
        )
