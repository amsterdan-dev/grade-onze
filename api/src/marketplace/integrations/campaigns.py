"""Compose the campaign, selection and payment ledgers under a single commit."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
from typing import cast
from uuid import UUID

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import DBAPIError

from marketplace.modules.campaigns.public import (
    CampaignConflict,
    CampaignDenied,
    Credentials,
    Desk,
    Document,
    Group,
    Purchase,
    SnapshotChanged,
)
from marketplace.modules.platform.public import StoreAccess

from .team_sales import TeamConflict, TeamSales


class Payments:
    def __init__(self, sales: TeamSales) -> None:
        self.sales = sales

    def purchases(self) -> tuple[Purchase, ...]:
        return tuple(
            Purchase(
                s.member_id,
                tuple((line.id, cast(Group, line.group)) for line in s.active),
                s.blocked,
                s.paid,
            )
            for s in self.sales.facts()
        )

    def receipts(self, numbers: dict[UUID, int]) -> list[Document]:
        return [
            asdict(r.sale) | {"payment": asdict(r.payment), "number": numbers.get(r.sale.member_id)}
            for r in self.sales.receipts(self.sales.facts())
        ]

    def open(self, member: UUID, revision: int, prices: dict[str, int]) -> None:
        self.sales.open(member, revision, prices)

    def event(self, member: UUID, key: UUID, event: str, adjustment: UUID | None) -> None:
        self.sales.event(member, key, event, adjustment)

    def adjust(self, member: UUID, key: UUID, amount: int, line: UUID | None) -> None:
        self.sales.adjust(member, key, amount, line)

    def expire(self) -> None:
        self.sales.expire_due()

    def compensate(self) -> None:
        self.sales.compensate()


class StoreCampaigns:
    def __init__(
        self,
        engine: Engine,
        access: StoreAccess,
        factory: Callable[[Connection, UUID, UUID, Payments], Desk],
    ) -> None:
        self.engine = engine
        self.access = access
        self.factory = factory

    @contextmanager
    def transaction(self, user: Credentials, campaign: UUID, snapshot: bool) -> Iterator[Desk]:
        with self.checkout(user, campaign, snapshot) as context:
            yield context[0]

    @contextmanager
    def checkout(
        self, user: Credentials, campaign: UUID, snapshot: bool
    ) -> Iterator[tuple[Desk, Connection, UUID]]:
        try:
            with self.engine.begin() as db:
                if snapshot:
                    db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
                db.execute(text("SET LOCAL statement_timeout='5s'"))
                shop, actor = self.access.resolve(db, user.host, (user.token, user.csrf))
                if not actor:
                    raise CampaignDenied
                payments = Payments(TeamSales(db, shop, campaign, actor))
                yield self.factory(db, shop, campaign, payments), db, shop
        except TeamConflict as exc:
            raise CampaignConflict from exc
        except DBAPIError as exc:
            code = getattr(exc.orig, "sqlstate", None)
            if code == "40001" and snapshot:
                raise SnapshotChanged from exc
            if code == "42501":
                raise CampaignDenied from exc
            if code in ("23505", "23514", "40001", "40P01", "55P03"):
                raise CampaignConflict from exc
            raise
