from collections.abc import Callable
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Request
from pydantic import BaseModel, ConfigDict, Field

from ..application.service import Fulfillment, User

type Kind = Literal["order", "campaign"]
type Verb = Literal[
    "check",
    "ship",
    "pickup",
    "receive",
    "missing",
    "defect",
    "request",
    "return",
    "replace",
    "exchange",
]
type Token = Annotated[str, Header()]


class DispatchCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Verb
    revision: int = Field(ge=0, strict=True)
    pieces: list[UUID] = Field(min_length=1, max_length=600)
    shipment: UUID | None = None
    proof: str | None = Field(default=None, pattern=r"^[A-Z0-9][A-Z0-9.-]{2,47}$")
    reason: str | None = Field(default=None, min_length=2, max_length=240)
    size: Literal["P", "M", "G", "GG"] | None = None
    cents: int | None = Field(default=None, ge=0, le=100000000, strict=True)


class DispatchReceipt(BaseModel):
    revision: int
    pieces: list[UUID]
    shipment: UUID | None
    replay: bool


class DispatchEvent(BaseModel):
    action: Verb
    revision: int
    pieces: list[UUID]
    shipment: UUID | None
    proof: str | None = None
    reason: str | None = None
    cents: int | None = None
    actor: UUID | None
    at: str


class DispatchPiece(BaseModel):
    id: UUID
    order_id: UUID
    line: UUID
    unit: int
    component: str
    size: str
    name: str
    factory_id: UUID | None = None
    origin: int | None = None
    factory_revision: int | None = None
    art_revision: int | None = None
    proof_id: UUID | None = None
    state: Literal[
        "ready",
        "checked",
        "transit",
        "received",
        "missing",
        "defect",
        "request",
        "returned",
        "superseded",
        "cancelled",
    ]
    source: UUID | None
    shipment: UUID | None
    allowed: bool


class DispatchBoard(BaseModel):
    editor: bool
    revision: int
    delivery: Literal["shipping", "pickup", "choice"]
    pieces: list[DispatchPiece]
    events: list[DispatchEvent]


def install_fulfillment(
    app: FastAPI,
    service: Fulfillment,
    user: Callable[[Request, str], User],
    problem: type[BaseModel],
) -> None:
    router = APIRouter(prefix="/api/fulfillment", tags=["fulfillment"])
    failures: dict[int | str, dict[str, object]] = {
        n: {"model": problem} for n in (401, 403, 404, 409, 422)
    }

    @router.get("/{kind}/{id}", operation_id="readFulfillment", responses=failures)
    def read(request: Request, kind: Kind, id: UUID, x_csrf_token: Token) -> DispatchBoard:
        return DispatchBoard.model_validate(service.read(user(request, x_csrf_token), kind, id))

    @router.post("/{kind}/{id}", operation_id="changeFulfillment", responses=failures)
    def submit(
        request: Request,
        kind: Kind,
        id: UUID,
        x_csrf_token: Token,
        idempotency_key: Annotated[UUID, Header()],
        body: DispatchCommand,
    ) -> DispatchReceipt:
        return DispatchReceipt.model_validate(
            service.change(
                user(request, x_csrf_token),
                kind,
                id,
                idempotency_key,
                body.model_dump(mode="json", exclude_none=True),
            )
        )

    app.include_router(router)
