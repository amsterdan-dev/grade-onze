from collections.abc import Callable
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from ..application.port import Service

type Identity = Callable[[Request, str], tuple[str, str, str]]
type Token = Annotated[str, Header()]
type Key = Annotated[UUID, Header()]
type Count = Annotated[int, Field(strict=True, ge=0, le=9007199254740991)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class FactoryCommand(Input):
    action: Literal[
        "release", "suspend", "start", "finish", "uncut", "reuse", "remake", "resume", "compensate"
    ]
    grid_revision: Count
    order_id: UUID | None
    revision: Count
    pieces: list[UUID] = Field(max_length=600)
    start: AwareDatetime | None = None
    hours: int | None = Field(default=None, ge=1, le=72, strict=True)
    reason: str | None = Field(default=None, min_length=2, max_length=240)
    cents: int | None = Field(default=None, ge=0, le=100000000, strict=True)
    confirmed: bool = Field(default=False, strict=True)


class BenchReceipt(BaseModel):
    order_id: UUID
    revision: int
    replay: bool
    authorized: bool
    action: str
    pieces: list[UUID]


class WorkPiece(BaseModel):
    required: bool
    id: UUID
    line: UUID
    group: str
    component: str
    size: str
    number: int
    name: str
    art_revision: int
    proof_id: UUID
    sponsor: str
    origin: int
    source: UUID | None
    state: Literal["pending", "started", "finished", "retired", "held", "reused"]


class BenchPlan(BaseModel):
    start: str | None
    hours: int
    units: int
    materials: dict[str, int]
    remaining: dict[str, int]
    stock: dict[str, int]


class BenchEvent(BaseModel):
    action: str
    actor: str
    at: str
    revision: int
    pieces: list[UUID]
    reason: str
    cents: int


class FactoryBoard(BaseModel):
    campaign_id: UUID
    grid_revision: int
    ready: bool
    blockers: list[str]
    order_id: UUID | None
    revision: int
    state: Literal["waiting", "authorized", "suspended"]
    pieces: list[WorkPiece]
    capacity: BenchPlan
    events: list[BenchEvent]


def install_factory(
    app: FastAPI, service: Service, user: Identity, problem: type[BaseModel]
) -> None:
    router = APIRouter(prefix="/api/campaigns/{campaign_id}", tags=["production"])
    errors: dict[int | str, dict[str, object]] = {
        code: {"model": problem} for code in (401, 403, 404, 409, 422)
    }

    @router.get("/factory", operation_id="readFactory", responses=errors)
    def read(request: Request, campaign_id: UUID, x_csrf_token: Token) -> FactoryBoard:
        return FactoryBoard.model_validate(service.read(user(request, x_csrf_token), campaign_id))

    @router.post(
        "/factory",
        operation_id="changeFactory",
        responses={
            **errors,
            201: {"model": BenchReceipt, "description": "Ordem emitida para este lote."},
        },
    )
    def change(
        request: Request,
        response: Response,
        campaign_id: UUID,
        body: FactoryCommand,
        x_csrf_token: Token,
        idempotency_key: Key,
    ) -> BenchReceipt:
        receipt = BenchReceipt.model_validate(
            service.change(
                user(request, x_csrf_token),
                campaign_id,
                idempotency_key,
                body.model_dump(mode="json", exclude_none=True),
            )
        )
        if receipt.action == "release" and not receipt.replay:
            response.status_code = 201
        return receipt

    app.include_router(router)
