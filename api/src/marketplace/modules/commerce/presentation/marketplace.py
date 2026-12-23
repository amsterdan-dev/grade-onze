from collections.abc import Callable
from typing import Annotated

from fastapi import FastAPI, Query, Request
from pydantic import BaseModel

from ..application.marketplace import Marketplace
from .carts import ShopProduct
from .purchases import PurchasesClosed


class MarketplaceItem(BaseModel):
    host: str
    store: str
    product: ShopProduct


class MarketplacePage(BaseModel):
    items: list[MarketplaceItem]
    next_after: str | None


def install_marketplace(
    app: FastAPI,
    marketplace: Marketplace,
    *,
    central: str,
    enabled: bool,
    host: Callable[[Request], str],
    problem: type[BaseModel],
) -> None:
    @app.get(
        "/api/marketplace",
        operation_id="browseMarketplace",
        tags=["commerce"],
        responses={404: {"model": problem}, 422: {"model": problem}},
    )
    def browse(
        request: Request,
        q: Annotated[str | None, Query(max_length=80)] = None,
        after: Annotated[str | None, Query(max_length=128)] = None,
    ) -> MarketplacePage:
        if not enabled or host(request) != central:
            raise PurchasesClosed
        page = marketplace.browse(q, after)
        return MarketplacePage(
            items=[
                MarketplaceItem(
                    host=item.host, store=item.store, product=ShopProduct.display(item.product)
                )
                for item in page.items
            ],
            next_after=page.next_after,
        )
