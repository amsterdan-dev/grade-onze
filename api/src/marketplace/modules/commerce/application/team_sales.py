"""Commercial decisions and financial obligations share the campaign transaction."""

from typing import Protocol
from uuid import UUID

from ..domain.team_sales import TeamConflict, TeamSale


class SalesJournal(Protocol):
    def open(self, member_id: UUID, revision: int, prices: dict[str, int]) -> UUID: ...
    def facts(self) -> tuple[TeamSale, ...]: ...
    def expire_due(self, *, closing: bool) -> None: ...
    def void(self, order: UUID, line: UUID, claim: UUID | None, *, closing: bool) -> None: ...


class Balance(Protocol):
    @property
    def available_cents(self) -> int: ...
    @property
    def disputed_cents(self) -> int: ...
    @property
    def status(self) -> str: ...


class Accounts(Protocol):
    def open(self, order_id: UUID, total_cents: int, actor: UUID) -> object: ...
    def read(self, order_id: UUID) -> Balance: ...
    def adjust(
        self,
        order_id: UUID,
        adjustment_id: UUID,
        amount_cents: int,
        reason: str,
        line_id: UUID | None = None,
        quantity: int = 0,
    ) -> object: ...


class TeamPurchases:
    def __init__(self, sales: SalesJournal, accounts: Accounts, actor: UUID) -> None:
        self.sales = sales
        self.accounts = accounts
        self.actor = actor

    def open(self, member_id: UUID, revision: int, prices: dict[str, int]) -> None:
        if not prices or any(type(p) is not int or p <= 0 for p in prices.values()):
            raise TeamConflict
        order = self.sales.open(member_id, revision, prices)
        self.accounts.open(order, sum(prices.values()), self.actor)

    def private(self, member_id: UUID) -> tuple[TeamSale, UUID]:
        for sale in self.sales.facts():
            if sale.member_id == member_id and sale.order_id is not None:
                return sale, sale.order_id
        raise TeamConflict

    def adjust(self, member_id: UUID, key: UUID, amount_cents: int, line_id: UUID | None) -> None:
        sale, order = self.private(member_id)
        if self.accounts.read(order).status != "paid":
            raise TeamConflict
        sale.adjust(amount_cents, line_id)
        if line_id is None:
            self.accounts.adjust(order, key, amount_cents, "discount")
        else:
            self.accounts.adjust(order, key, amount_cents, "cancel", line_id, 1)
            self.sales.void(order, line_id, key, closing=False)

    def compensate(self) -> tuple[TeamSale, ...]:
        self.sales.expire_due(closing=True)
        for sale in self.sales.facts():
            if not sale.order_id:
                raise TeamConflict
            if not sale.active:
                continue
            balance = self.accounts.read(sale.order_id)
            if balance.disputed_cents:
                # Keep both the piece and the money blocked until the dispute is settled.
                continue
            claims = {claim.line_id: claim for claim in sale.compensation(balance.available_cents)}
            for line in sale.active:
                claim = claims.get(line.id)
                if claim:
                    self.accounts.adjust(sale.order_id, claim.id, claim.cents, "cancel", line.id, 1)
                self.sales.void(sale.order_id, line.id, claim.id if claim else None, closing=True)
        return self.sales.facts()
