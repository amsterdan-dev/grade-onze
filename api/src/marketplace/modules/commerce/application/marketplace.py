"""Read only the shelves a visitor could open on each participating host."""

import re
from collections.abc import Callable
from dataclasses import dataclass

from ..domain.cart import InvalidCart
from ..domain.catalog import SKU_PATTERN
from .carts import Product
from .page import PAGE_SIZE


@dataclass(frozen=True, slots=True)
class Listing:
    host: str
    store: str
    product: Product


@dataclass(frozen=True, slots=True)
class Collection:
    items: list[Listing]
    next_after: str | None = None


type Shelf = Callable[[str, str | None, str | None], tuple[str, list[Product]] | None]


class Marketplace:
    def __init__(self, stores: tuple[str, ...], shelf: Shelf) -> None:
        self.hosts = sorted(set(stores))
        self.shelf = shelf

    def browse(self, query: str | None = None, after: str | None = None) -> Collection:
        if query is not None and not query.isprintable():
            raise InvalidCart
        start, _, code = (after or "").partition("/")
        if after is not None and (
            start not in self.hosts
            or not 3 <= len(code) <= 48
            or not re.fullmatch(SKU_PATTERN, code)
        ):
            raise InvalidCart
        items: list[Listing] = []
        for host in self.hosts:
            if host < start:
                continue
            shelf = self.shelf(
                host, query.strip() if query else None, code if host == start else None
            )
            if shelf is None:
                continue
            name, products = shelf
            for product in products:
                if len(items) == PAGE_SIZE:
                    last = items[-1]
                    return Collection(items, f"{last.host}/{last.product.sku}")
                items.append(Listing(host, name, product))
        return Collection(items)
