from collections.abc import Callable
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Request
from pydantic import BaseModel, ConfigDict, Field

from ..application.purchases import BuyerDenied, Identity, Purchases
from ..domain.purchase import MAX_QUANTITY, Offer, Receipt, Selection
from .catalog import StockCode


class PurchasesClosed(Exception):
    pass


class PublicOffer(BaseModel):
    id: UUID
    sku: str
    name: str
    revision: int
    unit_cents: int
    sizes: list[str]

    @classmethod
    def from_offer(cls, offer: Offer) -> PublicOffer:
        return cls(
            id=offer.id,
            sku=offer.sku,
            name=offer.name,
            revision=offer.revision,
            unit_cents=offer.unit_cents,
            sizes=list(offer.sizes),
        )


class CollectionPage(BaseModel):
    items: list[PublicOffer]
    next_after: str | None


class DisplayOffer(BaseModel):
    purchases_enabled: bool
    offer: PublicOffer | None


class PurchaseSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offer_id: UUID
    sku: str = Field(min_length=1, max_length=48, pattern="^[A-Z0-9-]+$")
    revision: int = Field(strict=True, ge=1, le=9007199254740991)
    size: str = Field(min_length=1, max_length=8)
    quantity: int = Field(strict=True, ge=1, le=MAX_QUANTITY)

    def selection(self) -> Selection:
        return Selection(self.offer_id, self.sku, self.revision, self.size, self.quantity)


class PurchaseReceipt(PurchaseSelection):
    id: UUID
    operation: UUID
    name: str
    unit_cents: int
    total_cents: int
    placed_at: datetime

    @classmethod
    def from_order(cls, order: Receipt) -> PurchaseReceipt:
        item = order.selection
        return cls(
            id=order.id,
            operation=order.operation,
            offer_id=item.offer_id,
            sku=item.sku,
            revision=item.revision,
            size=item.size,
            quantity=item.quantity,
            name=order.name,
            unit_cents=order.unit_cents,
            total_cents=order.total_cents,
            placed_at=order.placed_at,
        )


class PurchaseHistory(BaseModel):
    purchases: list[PurchaseReceipt]


def install_purchases(
    app: FastAPI,
    service: Purchases,
    *,
    enabled: bool,
    cookie: str,
    host: Callable[[Request], str],
    mutation_host: Callable[[Request], str],
    problem: type[BaseModel],
) -> None:
    router = APIRouter(prefix="/api", tags=["commerce"])
    errors: dict[int | str, dict[str, object]] = {
        code: {"model": problem} for code in (401, 403, 404, 422)
    }

    def identity(request: Request, csrf: str) -> Identity:
        if not enabled:
            raise PurchasesClosed
        if len(request.headers.getlist("x-csrf-token")) != 1:
            raise BuyerDenied
        return Identity(request.cookies.get(cookie, ""), csrf)

    @router.get(
        "/display-offer", operation_id="readDisplayOffer", responses={404: {"model": problem}}
    )
    def display(request: Request) -> DisplayOffer:
        offer = service.display(host(request), enabled=enabled)
        if offer is None:
            return DisplayOffer(offer=None, purchases_enabled=enabled)
        return DisplayOffer(
            purchases_enabled=enabled,
            offer=PublicOffer.from_offer(offer),
        )

    @router.get(
        "/collection",
        operation_id="readCollection",
        responses={404: {"model": problem}, 422: {"model": problem}},
    )
    def collection(request: Request, after: StockCode | None = None) -> CollectionPage:
        result = service.collection(host(request), after, enabled=enabled)
        return CollectionPage(
            items=[PublicOffer.from_offer(item) for item in result.items],
            next_after=result.next_after,
        )

    @router.get("/demo-purchases", operation_id="readDemoPurchases", responses=errors)
    def history(request: Request, x_csrf_token: Annotated[str, Header()]) -> PurchaseHistory:
        orders = service.history(host(request), identity(request, x_csrf_token))
        return PurchaseHistory(purchases=[PurchaseReceipt.from_order(order) for order in orders])

    @router.post(
        "/demo-purchases",
        operation_id="placeDemoPurchase",
        responses={**errors, 409: {"model": problem}},
    )
    def place(
        request: Request,
        body: PurchaseSelection,
        idempotency_key: Annotated[UUID, Header()],
        x_csrf_token: Annotated[str, Header()],
    ) -> PurchaseReceipt:
        if len(request.headers.getlist("idempotency-key")) != 1:
            raise BuyerDenied
        order = service.place(
            mutation_host(request),
            identity(request, x_csrf_token),
            idempotency_key,
            body.selection(),
        )
        return PurchaseReceipt.from_order(order)

    app.include_router(router)
