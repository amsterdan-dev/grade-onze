"""Bridge between the campaign coordinator, commerce and the payment book."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import cast, get_args
from uuid import UUID, uuid5

from sqlalchemy import Connection

from marketplace.modules.commerce.public import (
    TeamConflict,
    TeamJournal,
    TeamLine,
    TeamPurchases,
    TeamSale,
)
from marketplace.modules.payments.public import Finance, FinanceConflict, Simulation, Statement

__all__ = ["TeamConflict", "TeamLine", "TeamReceipt", "TeamSale", "TeamSales"]


@dataclass(frozen=True, slots=True)
class TeamReceipt:
    sale: TeamSale
    payment: Statement


@contextmanager
def _payment() -> Iterator[None]:
    try:
        yield
    except FinanceConflict as exc:
        raise TeamConflict from exc


class TeamSales:
    """Only the owner and a store editor can obtain a private receipt."""

    def __init__(self, db: Connection, shop: UUID, campaign_id: UUID, actor: UUID) -> None:
        self.journal = TeamJournal(db, shop, campaign_id)
        self.finance = Finance(db, shop)
        self.purchases = TeamPurchases(self.journal, self.finance, actor)
        self.actor = actor

    def facts(self) -> tuple[TeamSale, ...]:
        return self.journal.facts()

    def receipts(self, sales: tuple[TeamSale, ...]) -> tuple[TeamReceipt, ...]:
        """Reuse the coordinator's projection. Finance checks access for each visible order."""
        with _payment():
            return tuple(
                TeamReceipt(sale, self.finance.read(sale.order_id))
                for sale in sales
                if sale.order_id is not None
            )

    def read(self, member_id: UUID) -> TeamReceipt:
        sale, order = self.purchases.private(member_id)
        with _payment():
            return TeamReceipt(sale, self.finance.read(order))

    def open(self, member_id: UUID, revision: int, prices: dict[str, int]) -> TeamReceipt:
        with _payment():
            self.purchases.open(member_id, revision, prices)
        return self.read(member_id)

    def event(
        self, member_id: UUID, key: UUID, action: str, adjustment_id: UUID | None = None
    ) -> TeamReceipt:
        sale, order = self.purchases.private(member_id)
        if action in {"issue", "timeout"} and not sale.can_issue:
            raise TeamConflict
        with _payment():
            if action == "retry" and adjustment_id:
                self.finance.retry(order, adjustment_id)
            elif action in get_args(Simulation.__value__):
                event_id = uuid5(order, f"team-event/{self.actor}/{key}")
                self.finance.simulate(order, cast(Simulation, action), event_id, adjustment_id)
            else:
                raise TeamConflict
        return self.read(member_id)

    def adjust(
        self, member_id: UUID, key: UUID, amount_cents: int, line_id: UUID | None = None
    ) -> TeamReceipt:
        with _payment():
            receipt = self.read(member_id)
            if any(item.id == key for item in receipt.payment.adjustments):
                # The book verifies the publisher and the complete original payload.
                self.finance.adjust(
                    receipt.payment.order_id,
                    key,
                    amount_cents,
                    "cancel" if line_id else "discount",
                    line_id,
                    int(line_id is not None),
                )
                return receipt
            self.purchases.adjust(member_id, key, amount_cents, line_id)
        return self.read(member_id)

    def expire_due(self) -> tuple[TeamSale, ...]:
        self.journal.expire_due(closing=False)
        return self.facts()

    def compensate(self) -> tuple[TeamSale, ...]:
        with _payment():
            return self.purchases.compensate()
