"""Public interface for the checkout unit of work and the local rehearsal."""

from secrets import token_bytes
from uuid import UUID

from sqlalchemy import Connection

from .application.finance import Payments
from .domain.ledger import (
    Adjustment,
    AdjustmentReason,
    FinanceConflict,
    PaymentStatus,
    RefundStatus,
    Simulation,
    Statement,
)
from .domain.settlement import DailyReport
from .infrastructure.postgres import Postgres
from .infrastructure.settlement import daily_report
from .infrastructure.simulator import Simulator


class Finance(Payments):
    def __init__(self, db: Connection, store_id: UUID) -> None:
        super().__init__(Postgres(db, store_id), Simulator(token_bytes(32)))


__all__ = [
    "Adjustment",
    "AdjustmentReason",
    "DailyReport",
    "Finance",
    "FinanceConflict",
    "PaymentStatus",
    "RefundStatus",
    "Simulation",
    "Statement",
    "daily_report",
]
