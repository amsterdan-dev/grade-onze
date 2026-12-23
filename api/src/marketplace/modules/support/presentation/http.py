"""The central origin never accepts store or moderation cookies."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from ..application.service import Identity, Service
from ..domain.case import SignedOut, SupportDenied

type HeaderValue = Annotated[str, Header()]
type SupportTopic = Literal["missing", "defect", "return", "payment", "other"]


class SupportLogin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    host: str | None = Field(max_length=253)
    email: str = Field(min_length=3, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=256)


class SupportSession(BaseModel):
    expires_at: datetime
    csrf: str
    role: Literal["buyer", "agent"]
    host: str | None


class SupportItem(BaseModel):
    store_id: UUID
    store_name: str
    host: str
    order_id: UUID
    number: int
    case_id: UUID | None
    topic: SupportTopic | None
    case_state: Literal["open", "resolved"] | None
    security: bool
    accessible: bool
    access_until: datetime | None


class SupportQueue(BaseModel):
    items: list[SupportItem]


class SupportIncident(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    host: str = Field(min_length=1, max_length=253)
    number: int = Field(ge=1, le=9007199254740991, strict=True)
    topic: SupportTopic
    note: str = Field(min_length=8, max_length=240)
    password: SecretStr = Field(min_length=1, max_length=256)
    verified: bool = Field(strict=True)


class SupportCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal[
        "open",
        "access",
        "adjust",
        "retry",
        "refund",
        "refund_timeout",
        "fail_refund",
        "reconcile",
        "resolve",
        "rate",
    ]
    case_id: UUID | None = None
    topic: SupportTopic | None = None
    note: str | None = Field(default=None, min_length=8, max_length=240)
    password: SecretStr | None = Field(default=None, min_length=1, max_length=256)
    verified: bool = Field(default=False, strict=True)
    adjustment_id: UUID | None = None
    reason: Literal["discount", "cancel"] | None = None
    line_id: UUID | None = None
    quantity: int = Field(default=0, ge=0, le=10, strict=True)
    amount_cents: int = Field(default=0, ge=0, le=9007199254740991, strict=True)
    stars: int | None = Field(default=None, ge=1, le=5, strict=True)
    share: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def check(self) -> Self:
        action = self.action
        if (action in {"access", "open", "resolve"}) != bool(self.note) or (
            (action == "access") != bool(self.password)
            or (action == "open") != bool(self.topic)
            or (action == "rate") != (self.stars is not None)
            or (action in {"retry", "refund", "refund_timeout", "fail_refund", "reconcile"})
            != (self.adjustment_id is not None)
            or (action != "rate" and "share" in self.model_fields_set)
            or (self.verified and action != "access")
            or (action == "adjust") != bool(self.reason)
            or (action != "adjust" and self.amount_cents != 0)
            or (self.reason == "discount" and self.amount_cents == 0)
            or (self.reason == "cancel" and "amount_cents" not in self.model_fields_set)
            or (self.reason == "cancel") != (self.line_id is not None)
            or (self.reason == "cancel") != (self.quantity > 0)
        ):
            raise ValueError("Confira os campos da decisão")
        return self


class SupportAdjustment(BaseModel):
    id: UUID
    reason: Literal["cancel", "discount", "excess", "undeliverable"]
    line_id: UUID | None
    quantity: int
    amount_cents: int
    attempt_id: UUID
    status: Literal["queued", "uncertain", "failed", "refunded"]


class SupportPayment(BaseModel):
    order_id: UUID
    attempt_id: UUID
    status: Literal[
        "queued", "pending", "uncertain", "failed", "paid", "expired", "held", "resolution"
    ]
    total_cents: int
    captured_cents: int
    refunded_cents: int
    pending_cents: int
    available_cents: int
    disputed_cents: int
    excess_cents: int
    net_cents: int
    currency: Literal["BRL"]
    adjustments: list[SupportAdjustment]


class SupportLine(BaseModel):
    id: UUID
    title: str
    quantity: int
    cancelled: int
    next_return_cents: int | None


class SupportEntry(BaseModel):
    action: str
    at: datetime
    note: str | None
    reference: UUID


class SupportOrder(BaseModel):
    item: SupportItem
    lines: list[SupportLine]
    payment: SupportPayment
    charge_state: Literal["queued", "delivered", "uncertain", "held", "expiring", "closed"]
    delivered: bool
    stars: int | None
    history: list[SupportEntry]


def install_support(
    app: FastAPI,
    service: Service,
    central: Callable[[Request], None],
    problem: type[BaseModel],
    *,
    local: bool,
) -> None:
    router = APIRouter(prefix="/api", tags=["support"])
    cookie = "grade_support_dev" if local else "__Host-grade-support"
    errors: dict[int | str, dict[str, object]] = {
        code: {"model": problem} for code in (401, 403, 404, 409, 422)
    }

    def session(request: Request) -> str:
        central(request)
        token = request.cookies.get(cookie)
        if not token:
            raise SignedOut
        return token

    def auth(request: Request, csrf: str) -> Identity:
        token = session(request)
        if len(request.headers.getlist("x-csrf-token")) != 1:
            raise SupportDenied
        return Identity(token, csrf)

    @router.post("/support-session", operation_id="startSupportSession", responses=errors)
    def start(request: Request, body: SupportLogin, response: Response) -> SupportSession:
        central(request)
        token, result = service.login(
            body.host, body.email, body.password.get_secret_value(), request.cookies.get(cookie, "")
        )
        response.set_cookie(
            cookie, token, httponly=True, samesite="strict", secure=not local, path="/", max_age=900
        )
        return SupportSession.model_validate(result)

    @router.get("/support-session", operation_id="readSupportSession", responses=errors)
    def current(request: Request) -> SupportSession:
        return SupportSession.model_validate(service.read(session(request)))

    @router.delete(
        "/support-session", operation_id="endSupportSession", responses=errors, status_code=204
    )
    def end(request: Request, response: Response, x_csrf_token: HeaderValue) -> None:
        service.logout(auth(request, x_csrf_token))
        response.delete_cookie(cookie, httponly=True, samesite="strict", secure=not local, path="/")

    @router.get("/support", operation_id="listSupport", responses=errors)
    def queue(request: Request, x_csrf_token: HeaderValue) -> SupportQueue:
        return SupportQueue.model_validate({"items": service.queue(auth(request, x_csrf_token))})

    @router.post(
        "/support/incident", operation_id="openSupportIncident", responses=errors, status_code=202
    )
    def incident(
        request: Request,
        body: SupportIncident,
        x_csrf_token: HeaderValue,
        idempotency_key: Annotated[UUID, Header()],
    ) -> SupportItem:
        identity = auth(request, x_csrf_token)
        if len(request.headers.getlist("idempotency-key")) != 1:
            raise SupportDenied
        result = service.incident(
            identity,
            idempotency_key,
            body.model_dump(exclude={"password"}),
            body.password.get_secret_value(),
        )
        return SupportItem.model_validate(result)

    path = "/support/{store_id}/{order_id}"

    @router.get(path, operation_id="readSupport", responses=errors)
    def read(
        request: Request, store_id: UUID, order_id: UUID, x_csrf_token: HeaderValue
    ) -> SupportOrder:
        return SupportOrder.model_validate(
            service.order(auth(request, x_csrf_token), store_id, order_id)
        )

    @router.post(path, operation_id="changeSupport", responses=errors, status_code=202)
    def change(
        request: Request,
        store_id: UUID,
        order_id: UUID,
        body: SupportCommand,
        x_csrf_token: HeaderValue,
        idempotency_key: Annotated[UUID, Header()],
    ) -> SupportOrder:
        identity = auth(request, x_csrf_token)
        if len(request.headers.getlist("idempotency-key")) != 1:
            raise SupportDenied
        password = body.password.get_secret_value() if body.password else ""
        result = service.order(
            identity,
            store_id,
            order_id,
            (
                idempotency_key,
                body.model_dump(exclude={"password"} if body.share else {"password", "share"}),
                password,
            ),
        )
        return SupportOrder.model_validate(result)

    app.include_router(router)
