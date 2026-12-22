from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from ..application.carts import Carts, Product, distinct_prints
from ..application.purchases import BuyerDenied, Identity
from ..domain.cart import Basket, CartAction, ChangeCart, Choice, Color, Delivery, InvalidCart
from ..domain.catalog import MAX_REVISION, SKU_PATTERN
from ..domain.purchase import MAX_QUANTITY
from .catalog import StockCode
from .purchases import PurchasesClosed


class SizeGuide(BaseModel):
    size: str
    width_cm: int
    length_cm: int


GUIDE = (
    SizeGuide(size="P", width_cm=48, length_cm=68),
    SizeGuide(size="M", width_cm=51, length_cm=70),
    SizeGuide(size="G", width_cm=54, length_cm=72),
    SizeGuide(size="GG", width_cm=57, length_cm=74),
)


class ShopVariant(BaseModel):
    sku: str
    color: Color
    sizes: list[str]


class ShopProduct(BaseModel):
    offer_id: UUID
    sku: str
    name: str
    revision: int
    unit_cents: int
    variants: list[ShopVariant]

    @classmethod
    def display(cls, product: Product) -> ShopProduct:
        offer = product.offer
        return cls(
            offer_id=offer.id,
            sku=offer.sku,
            name=offer.name,
            revision=offer.revision,
            unit_cents=offer.unit_cents,
            variants=[
                ShopVariant.model_validate(item, from_attributes=True) for item in product.variants
            ],
        )


class ShopPage(BaseModel):
    host: str
    distinct_prints: bool
    items: list[ShopProduct]
    next_after: str | None
    guide: list[SizeGuide]


class CartLine(BaseModel):
    id: UUID
    offer_id: UUID
    sku: str
    name: str
    revision: int
    unit_cents: int
    color: Color
    size: str
    quantity: int
    print: str | None


class CartState(BaseModel):
    host: str
    intent: UUID
    revision: int
    lines: list[CartLine]
    delivery: Delivery
    coupon: str | None
    subtotal_cents: int
    discount_cents: int
    shipping_cents: int
    total_cents: int
    valid_until: datetime | None

    @classmethod
    def review(cls, host: str, cart: Basket) -> CartState:
        return cls(
            host=host,
            intent=cart.intent,
            revision=cart.revision,
            lines=[CartLine.model_validate(line, from_attributes=True) for line in cart.lines],
            delivery=cart.delivery,
            coupon=cart.coupon,
            subtotal_cents=cart.subtotal_cents,
            discount_cents=cart.discount_cents,
            shipping_cents=cart.shipping_cents,
            total_cents=cart.total_cents,
            valid_until=cart.valid_until,
        )


class CartSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offer_id: UUID
    revision: int = Field(strict=True, ge=1, le=MAX_REVISION)
    sku: str = Field(min_length=3, max_length=51, pattern=SKU_PATTERN)
    size: str = Field(min_length=1, max_length=2)
    quantity: int = Field(strict=True, ge=1, le=MAX_QUANTITY)
    print: Annotated[str, Field(min_length=1, max_length=40)] | None

    def choice(self) -> Choice:
        return Choice(self.offer_id, self.revision, self.sku, self.size, self.quantity, self.print)


class CartChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: UUID
    revision: int = Field(strict=True, ge=1, le=MAX_REVISION)
    action: CartAction
    line_id: UUID | None
    selection: CartSelection | None
    delivery: Delivery | None
    coupon: Annotated[str, Field(min_length=1, max_length=32)] | None

    def command(self) -> ChangeCart:
        return ChangeCart(
            self.intent,
            self.revision,
            self.action,
            self.line_id,
            self.selection.choice() if self.selection else None,
            self.delivery,
            self.coupon,
        )


def install_carts(
    app: FastAPI,
    service: Carts,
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
        "/shop",
        operation_id="browseShop",
        responses={404: {"model": problem}, 422: {"model": problem}},
    )
    def browse(
        request: Request,
        q: Annotated[str | None, Query(max_length=80)] = None,
        color: Color | None = None,
        size: Literal["P", "M", "G", "GG"] | None = None,
        after: StockCode | None = None,
    ) -> ShopPage:
        if not enabled:
            raise PurchasesClosed
        if q is not None and not q.isprintable():
            raise InvalidCart
        address = host(request)
        page = service.browse(address, q.strip() if q else None, color, size, after)
        return ShopPage(
            host=address,
            distinct_prints=distinct_prints(address),
            items=[ShopProduct.display(item) for item in page.items],
            next_after=page.next_after,
            guide=list(GUIDE),
        )

    @router.get("/cart", operation_id="readCart", responses=errors)
    def read(request: Request, x_csrf_token: Annotated[str, Header()]) -> CartState:
        address = host(request)
        return CartState.review(address, service.read(address, identity(request, x_csrf_token)))

    @router.post("/cart", operation_id="changeCart", responses={**errors, 409: {"model": problem}})
    def change(
        request: Request,
        body: CartChange,
        idempotency_key: Annotated[UUID, Header()],
        x_csrf_token: Annotated[str, Header()],
    ) -> CartState:
        if len(request.headers.getlist("idempotency-key")) != 1:
            raise BuyerDenied
        address = mutation_host(request)
        result = service.change(
            address, identity(request, x_csrf_token), idempotency_key, body.command()
        )
        return CartState.review(address, result)

    app.include_router(router)
