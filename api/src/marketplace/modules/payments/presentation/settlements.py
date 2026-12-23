from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Request
from pydantic import BaseModel, ConfigDict, Field

from ..application.settlements import (
    Identity,
    SettlementInstruction,
    SettlementReceipt,
    SettlementReport,
    SettlementService,
)
from ..domain.payouts import SettlementAction
from .reports import install_reports


class SettlementEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: SettlementAction
    amount_cents: int = Field(strict=True, gt=0, le=9007199254740991)
    revision: str = Field(pattern="^[0-9a-f]{64}$")


def install_settlements(
    app: FastAPI,
    service: SettlementService,
    user: Callable[[Request, str], Identity],
    problem: type[BaseModel],
) -> None:
    router = APIRouter(prefix="/api/settlements", tags=["settlements"])
    errors: dict[int | str, dict[str, object]] = {
        code: {"model": problem} for code in (401, 403, 404, 409, 422)
    }

    @router.get("", operation_id="readSettlements", responses=errors)
    def read(
        request: Request, x_csrf_token: Annotated[str, Header()], day: date | None = None
    ) -> SettlementReport:
        return service.read(user(request, x_csrf_token), day or datetime.now(UTC).date())

    @router.post("/{order_id}/events", operation_id="recordSettlement", responses=errors)
    def record(
        request: Request,
        order_id: UUID,
        body: SettlementEvent,
        x_csrf_token: Annotated[str, Header()],
        idempotency_key: Annotated[UUID, Header()],
    ) -> SettlementReceipt:
        return service.record(
            user(request, x_csrf_token),
            order_id,
            idempotency_key,
            SettlementInstruction(body.action, body.amount_cents, body.revision),
        )

    install_reports(router, service, user, errors)
    app.include_router(router)
