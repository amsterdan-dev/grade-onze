from collections.abc import Callable
from datetime import date
from typing import Annotated, Self
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..application.reports import SalesReport
from ..application.settlements import Identity, SettlementService
from ..domain.ledger import FinanceConflict
from ..domain.reports import Period


class SalesPeriod(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: date
    end: date
    cost_per_order_cents: int = Field(ge=0, le=100_000_000)

    def period(self) -> Period:
        return Period(self.start, self.end, self.cost_per_order_cents)

    @model_validator(mode="after")
    def valid(self) -> Self:
        try:
            self.period()
        except FinanceConflict as error:
            raise ValueError("Confira o período de 1 a 31 dias.") from error
        return self


class SalesExport(SalesPeriod):
    cost_per_order_cents: int = Field(strict=True, ge=0, le=100_000_000)
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")


def install_reports(
    router: APIRouter,
    service: SettlementService,
    user: Callable[[Request, str], Identity],
    errors: dict[int | str, dict[str, object]],
) -> None:
    @router.get("/report", operation_id="readSalesReport", responses=errors)
    def read(
        request: Request,
        x_csrf_token: Annotated[str, Header()],
        period: Annotated[SalesPeriod, Query()],
    ) -> SalesReport:
        return service.sales(user(request, x_csrf_token), period.period(), None, None)

    @router.post("/exports", operation_id="exportSalesReport", responses=errors)
    def export(
        request: Request,
        x_csrf_token: Annotated[str, Header()],
        idempotency_key: Annotated[UUID, Header()],
        body: SalesExport,
    ) -> SalesReport:
        return service.sales(
            user(request, x_csrf_token), body.period(), idempotency_key, body.revision
        )
