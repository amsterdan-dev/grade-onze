from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Request
from pydantic import BaseModel, ConfigDict, Field

from ..application.orders import Destination, DirectSales, Event, Receipt, Review, Scope
from ..application.purchases import BuyerDenied, Identity
from ..domain.order import RefundRequest
from .carts import CartLine, CartState
from .purchases import PurchasesClosed

type Token = Annotated[str, Header()]
type OperationKey = Annotated[UUID, Header()]
type LabAction = Literal[
    "issue",
    "capture",
    "timeout",
    "expire",
    "refund",
    "fail_refund",
    "refund_timeout",
    "retry",
    "excess",
    "dispute",
    "release_dispute",
    "reconcile",
]


class AcceptedReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: UUID
    revision: int = Field(strict=True, ge=1, le=9007199254740991)
    total_cents: int = Field(strict=True, gt=0, le=9007199254740991)
    destination: Destination | None


class PaymentEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: LabAction
    adjustment_id: UUID | None


class AdjustmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Literal["cancel", "discount"]
    line_id: UUID | None
    quantity: int = Field(strict=True, ge=0, le=10)
    amount_cents: int = Field(
        strict=True,
        # Keep exclusiveMinimum in OpenAPI. Integer cents now also accept zero.
        gt=-1,
        le=9007199254740991,
        description="Zero somente ao cancelar unidades sem valor adicional a devolver.",
    )


class OrderAdjustment(BaseModel):
    id: UUID
    reason: Literal["cancel", "discount", "excess", "undeliverable"]
    line_id: UUID | None
    quantity: int
    amount_cents: int
    attempt_id: UUID
    status: Literal["queued", "uncertain", "failed", "refunded"]


class OrderPayment(BaseModel):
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
    commission_cents: int | None
    net_cents: int
    seller_cents: int | None
    currency: Literal["BRL"]
    adjustments: list[OrderAdjustment]


class PurchasedLine(CartLine):
    net_cents: int
    cancelled: int
    next_return_cents: int | None


class OrderReceipt(BaseModel):
    host: str
    intent: UUID
    revision: int
    delivery: Literal["pickup", "shipping"]
    coupon: str | None
    subtotal_cents: int
    discount_cents: int
    shipping_cents: int
    total_cents: int
    valid_until: datetime | None
    id: UUID
    destination: Destination | None
    lines: list[PurchasedLine]
    placed_at: datetime
    expires_at: datetime
    reservation: Literal["reserved", "committed", "released"]
    payment: OrderPayment

    @classmethod
    def issued(cls, host: str, receipt: Receipt, *, office: bool = False) -> OrderReceipt:
        order = receipt.sale
        review = CartState.review(host, order.cart)
        payment = OrderPayment.model_validate(receipt.payment, from_attributes=True)
        if not office:
            payment.seller_cents = payment.commission_cents = None
        lines = [
            PurchasedLine(
                **piece.model_dump(),
                net_cents=line.net_cents,
                cancelled=line.cancelled,
                next_return_cents=(
                    line.cancellation_value(1, payment.available_cents)
                    if payment.status == "paid" and line.cancelled < line.quantity
                    else None
                ),
            )
            for piece, line in zip(review.lines, order.lines, strict=True)
        ]
        return cls(
            **review.model_dump(exclude={"lines"}),
            lines=lines,
            id=order.id,
            destination=order.review.destination,
            placed_at=order.placed_at,
            expires_at=order.expires_at,
            reservation=order.reservation,
            payment=payment,
        )


class OrderPage(BaseModel):
    items: list[OrderReceipt]
    next_after: UUID | None


def install_orders(
    app: FastAPI,
    sales: DirectSales,
    *,
    enabled: bool,
    cookie: str,
    host: Callable[[Request], str],
    mutation_host: Callable[[Request], str],
    problem: type[BaseModel],
) -> None:
    router = APIRouter(prefix="/api/orders", tags=["commerce"])
    errors: dict[int | str, dict[str, object]] = {
        code: {"model": problem} for code in (401, 403, 404, 409, 422)
    }

    def credentials(request: Request, csrf: str) -> Identity:
        if not enabled:
            raise PurchasesClosed
        if len(request.headers.getlist("x-csrf-token")) != 1 or (
            request.method == "POST" and len(request.headers.getlist("idempotency-key")) != 1
        ):
            raise BuyerDenied
        return Identity(request.cookies.get(cookie, ""), csrf)

    @router.get("", operation_id="readOrders", responses=errors)
    def history(
        request: Request,
        x_csrf_token: Token,
        scope: Scope = "personal",
        intent: UUID | None = None,
        after: UUID | None = None,
    ) -> OrderPage:
        name = host(request)
        page = sales.history(name, credentials(request, x_csrf_token), scope, intent, after)
        return OrderPage(
            items=[OrderReceipt.issued(name, item, office=scope == "store") for item in page.items],
            next_after=page.next_after,
        )

    @router.get("/{order_id}", operation_id="readOrder", responses=errors)
    def order(
        request: Request, order_id: UUID, x_csrf_token: Token, scope: Scope = "personal"
    ) -> OrderReceipt:
        name = host(request)
        return OrderReceipt.issued(
            name,
            sales.get(name, credentials(request, x_csrf_token), scope, order_id),
            office=scope == "store",
        )

    @router.post("", operation_id="confirmOrder", responses=errors)
    def confirm(
        request: Request, body: AcceptedReview, x_csrf_token: Token, idempotency_key: OperationKey
    ) -> OrderReceipt:
        name = mutation_host(request)
        receipt = sales.place(
            name, credentials(request, x_csrf_token), idempotency_key, Review(**body.model_dump())
        )
        return OrderReceipt.issued(name, receipt)

    @router.post("/{order_id}/events", operation_id="simulatePayment", responses=errors)
    def simulate(
        request: Request,
        order_id: UUID,
        body: PaymentEvent,
        x_csrf_token: Token,
        idempotency_key: OperationKey,
    ) -> OrderReceipt:
        name = mutation_host(request)
        event = Event(body.action, body.adjustment_id)
        receipt = sales.event(
            name,
            credentials(request, x_csrf_token),
            idempotency_key,
            order_id,
            event,
        )
        return OrderReceipt.issued(name, receipt, office=event.office)

    @router.post(
        "/{order_id}/adjustments",
        operation_id="requestAdjustment",
        status_code=202,
        responses=errors,
    )
    def adjust(
        request: Request,
        order_id: UUID,
        body: AdjustmentRequest,
        x_csrf_token: Token,
        idempotency_key: OperationKey,
    ) -> OrderReceipt:
        name = mutation_host(request)
        receipt = sales.adjust(
            name,
            credentials(request, x_csrf_token),
            idempotency_key,
            order_id,
            RefundRequest(**body.model_dump()),
        )
        return OrderReceipt.issued(name, receipt, office=True)

    app.include_router(router)
