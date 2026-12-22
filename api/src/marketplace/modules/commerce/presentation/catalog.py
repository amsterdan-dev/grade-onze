from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Request
from pydantic import BaseModel, ConfigDict, Field

from ..application.catalog import CatalogDenied, CatalogService
from ..application.purchases import Identity
from ..domain.catalog import (
    MAX_CENTS,
    MAX_REVISION,
    SKU_PATTERN,
    Action,
    Catalog,
    Change,
    Create,
    Entry,
)
from ..domain.purchase import SIZES

StockCode = Annotated[str, Field(min_length=3, max_length=48, pattern=SKU_PATTERN)]


class CatalogClosed(Exception):
    pass


class CatalogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=3, max_length=80)
    unit_cents: int = Field(strict=True, ge=1, le=MAX_CENTS)

    @classmethod
    def from_entry(cls, entry: Entry | None) -> CatalogEntry | None:
        if entry is None:
            return None
        return cls(name=entry.name, unit_cents=entry.unit_cents)


class CatalogState(BaseModel):
    host: str
    sku: str
    sizes: list[str]
    held: bool
    revision: int
    published: CatalogEntry | None
    draft: CatalogEntry | None

    @classmethod
    def from_catalog(cls, host: str, catalog: Catalog) -> CatalogState:
        return cls(
            host=host,
            sku=catalog.sku,
            sizes=list(catalog.sizes),
            held=catalog.held,
            revision=catalog.revision,
            published=CatalogEntry.from_entry(catalog.published),
            draft=CatalogEntry.from_entry(catalog.draft),
        )


class CatalogPage(BaseModel):
    host: str
    items: list[CatalogState]
    next_after: str | None


class NewCatalogItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: StockCode
    entry: CatalogEntry
    sizes: list[str] = Field(min_length=1, max_length=len(SIZES))

    def command(self) -> Create:
        return Create(self.sku, Entry(self.entry.name, self.entry.unit_cents), tuple(self.sizes))


class CatalogChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Action
    revision: int = Field(strict=True, ge=1, le=MAX_REVISION)
    entry: CatalogEntry | None

    def command(self) -> Change:
        entry = Entry(self.entry.name, self.entry.unit_cents) if self.entry else None
        return Change(self.action, self.revision, entry)


def install_catalog(
    app: FastAPI,
    service: CatalogService,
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
            raise CatalogClosed
        if len(request.headers.getlist("x-csrf-token")) != 1:
            raise CatalogDenied
        return Identity(request.cookies.get(cookie, ""), csrf)

    def source(request: Request) -> str:
        if len(request.headers.getlist("idempotency-key")) != 1:
            raise CatalogDenied
        return mutation_host(request)

    conflicts: dict[int | str, dict[str, object]] = {**errors, 409: {"model": problem}}

    @router.get("/catalog/items", operation_id="readCatalogItems", responses=errors)
    def items(
        request: Request, x_csrf_token: Annotated[str, Header()], after: StockCode | None = None
    ) -> CatalogPage:
        shop = host(request)
        data = service.items(shop, identity(request, x_csrf_token), after)
        return CatalogPage(
            host=shop,
            items=[CatalogState.from_catalog(shop, item) for item in data.items],
            next_after=data.next_after,
        )

    @router.post("/catalog/items", operation_id="createCatalogItem", responses=conflicts)
    def create(
        request: Request,
        body: NewCatalogItem,
        idempotency_key: Annotated[UUID, Header()],
        x_csrf_token: Annotated[str, Header()],
    ) -> CatalogState:
        shop = source(request)
        catalog = service.create(
            shop, identity(request, x_csrf_token), idempotency_key, body.command()
        )
        return CatalogState.from_catalog(shop, catalog)

    @router.get("/catalog/items/{sku}", operation_id="readCatalogItem", responses=conflicts)
    def item(
        request: Request, sku: StockCode, x_csrf_token: Annotated[str, Header()]
    ) -> CatalogState:
        shop = host(request)
        catalog = service.read(shop, identity(request, x_csrf_token), sku)
        return CatalogState.from_catalog(shop, catalog)

    @router.post("/catalog/items/{sku}", operation_id="changeCatalogItem", responses=conflicts)
    def change_item(
        request: Request,
        sku: StockCode,
        body: CatalogChange,
        idempotency_key: Annotated[UUID, Header()],
        x_csrf_token: Annotated[str, Header()],
    ) -> CatalogState:
        shop = source(request)
        catalog = service.change(
            shop, identity(request, x_csrf_token), idempotency_key, body.command(), sku
        )
        return CatalogState.from_catalog(shop, catalog)

    @router.get("/catalog", operation_id="readCatalog", responses=errors)
    def read(request: Request, x_csrf_token: Annotated[str, Header()]) -> CatalogState:
        shop = host(request)
        catalog = service.read(shop, identity(request, x_csrf_token))
        return CatalogState.from_catalog(shop, catalog)

    @router.post(
        "/catalog",
        operation_id="changeCatalog",
        responses=conflicts,
    )
    def change(
        request: Request,
        body: CatalogChange,
        idempotency_key: Annotated[UUID, Header()],
        x_csrf_token: Annotated[str, Header()],
    ) -> CatalogState:
        shop = source(request)
        catalog = service.change(
            shop, identity(request, x_csrf_token), idempotency_key, body.command()
        )
        return CatalogState.from_catalog(shop, catalog)

    app.include_router(router)
