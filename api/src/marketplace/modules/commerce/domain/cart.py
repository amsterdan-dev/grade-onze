"""A purchase intent names exactly one review of one customer's cart."""

import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Literal
from unicodedata import normalize
from uuid import UUID, uuid4

from .catalog import MAX_REVISION, SKU_PATTERN
from .purchase import MAX_QUANTITY, SIZES, Offer, OfferChanged

type Color = Literal["blue", "white", "green"]
type Delivery = Literal["pickup", "shipping"]
type CartAction = Literal["add", "edit", "remove", "terms"]
MAX_LINES = 20
COUPON = "TORCIDA10"
LIFETIME = timedelta(minutes=15)
FREIGHT_CENTS = 1_500


class InvalidCart(Exception):
    """A malformed selection or command."""


class CartConflict(Exception):
    """The proposed change cannot be applied to the current review."""


@dataclass(frozen=True, slots=True)
class Variant:
    sku: str
    color: Color
    sizes: tuple[str, ...]


def options(offer: Offer) -> tuple[Variant, ...]:
    # Additional models are available only in blue and white this season.
    return (
        Variant(offer.sku + "-AZ", "blue", offer.sizes),
        Variant(offer.sku + "-BR", "white", offer.sizes),
        Variant(offer.sku + "-VD", "green", offer.sizes if offer.sku == "ORLA-27" else ()),
    )


def _label(value: str) -> str:
    label = normalize("NFC", " ".join(value.split()).upper())
    if (
        len(value) > 40
        or not value.isprintable()
        or not 1 <= len(label) <= 20
        or not any(ch.isalpha() or ch.isdecimal() for ch in label)
        or not all(ch.isalpha() or ch.isdecimal() or ch in " -'\u2019" for ch in label)
    ):
        raise InvalidCart
    return label


@dataclass(frozen=True, slots=True)
class Choice:
    offer_id: UUID
    revision: int
    sku: str
    size: str
    quantity: int
    print: str | None

    def __post_init__(self) -> None:
        if (
            type(self.quantity) is not int
            or not 1 <= self.quantity <= MAX_QUANTITY
            or type(self.revision) is not int
            or not 1 <= self.revision <= MAX_REVISION
            or not 3 <= len(self.sku) <= 51
            or not re.fullmatch(SKU_PATTERN, self.sku)
            or self.size not in SIZES
        ):
            raise InvalidCart
        if self.print is not None:
            object.__setattr__(self, "print", _label(self.print))

    def line(self, offer: Offer | None, line_id: UUID) -> BasketLine:
        if offer is None or self.offer_id != offer.id or self.revision != offer.revision:
            raise OfferChanged
        for variant in options(offer):
            if variant.sku == self.sku and self.size in variant.sizes:
                return BasketLine(
                    line_id,
                    offer.id,
                    self.sku,
                    offer.name,
                    offer.revision,
                    offer.unit_cents,
                    variant.color,
                    self.size,
                    self.quantity,
                    self.print,
                )
        raise OfferChanged


@dataclass(frozen=True, slots=True)
class BasketLine:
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

    def verify(self, offer: Offer | None) -> None:
        selection = Choice(
            self.offer_id, self.revision, self.sku, self.size, self.quantity, self.print
        )
        if selection.line(offer, self.id) != self:
            raise OfferChanged


@dataclass(frozen=True, slots=True)
class ChangeCart:
    intent: UUID
    revision: int
    action: CartAction
    line_id: UUID | None
    selection: Choice | None
    delivery: Delivery | None
    coupon: str | None

    def __post_init__(self) -> None:
        if (
            type(self.revision) is not int
            or not 1 <= self.revision <= MAX_REVISION
            or self.action not in ("add", "edit", "remove", "terms")
            or (self.action in ("edit", "remove")) != (self.line_id is not None)
            or (self.action in ("add", "edit")) != (self.selection is not None)
        ):
            raise InvalidCart
        if self.action == "terms":
            if self.delivery not in ("pickup", "shipping") or self.coupon not in (None, COUPON):
                raise InvalidCart
        elif self.delivery is not None or self.coupon is not None:
            raise InvalidCart


@dataclass(frozen=True, slots=True)
class Basket:
    intent: UUID
    revision: int
    lines: tuple[BasketLine, ...]
    delivery: Delivery
    coupon: str | None
    valid_until: datetime | None

    @classmethod
    def empty(cls, revision: int = 1) -> Basket:
        return cls(uuid4(), revision, (), "pickup", None, None)

    @property
    def subtotal_cents(self) -> int:
        return sum(line.quantity * line.unit_cents for line in self.lines)

    @property
    def discount_cents(self) -> int:
        # Round half up once on the merchandise total, before shipping.
        return (self.subtotal_cents + 5) // 10 if self.coupon == COUPON else 0

    @property
    def shipping_cents(self) -> int:
        return FREIGHT_CENTS if self.delivery == "shipping" and self.lines else 0

    @property
    def total_cents(self) -> int:
        return self.subtotal_cents - self.discount_cents + self.shipping_cents

    def require(self, intent: UUID, revision: int) -> None:
        if self.intent != intent or self.revision != revision or revision >= MAX_REVISION:
            raise CartConflict

    def refresh(self, now: datetime) -> Basket:
        if self.valid_until is None or now < self.valid_until:
            return self
        return replace(
            self, intent=uuid4(), revision=self.revision + 1, coupon=None, valid_until=None
        )

    def change(
        self, command: ChangeCart, offer: Offer | None, distinct: bool, now: datetime
    ) -> Basket:
        self.refresh(now).require(command.intent, command.revision)
        if command.action == "terms":
            if not self.lines or command.delivery is None:
                raise CartConflict
            deadline = (self.valid_until or now + LIFETIME) if command.coupon else None
            return Basket(
                uuid4(), self.revision + 1, self.lines, command.delivery, command.coupon, deadline
            )

        lines = list(self.lines)
        if command.line_id:
            index = next((i for i, line in enumerate(lines) if line.id == command.line_id), None)
            if index is None:
                raise CartConflict
            lines.pop(index)
        else:
            index = len(lines)

        if command.selection:
            candidate = command.selection.line(offer, command.line_id or uuid4())
            if len(lines) >= MAX_LINES or (
                not distinct
                and any(
                    row.sku == candidate.sku
                    and row.size == candidate.size
                    and row.print != candidate.print
                    for row in lines
                )
            ):
                raise CartConflict
            lines.insert(index, candidate)
        if not lines:
            return Basket.empty(self.revision + 1)
        return replace(self, intent=uuid4(), revision=self.revision + 1, lines=tuple(lines))
