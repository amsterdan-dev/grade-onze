import os
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, Request, Response
from sqlalchemy import text

from marketplace.integrations.campaigns import StoreCampaigns
from marketplace.integrations.carts import StoreCarts
from marketplace.integrations.catalog import StoreCatalog
from marketplace.integrations.fulfillment import StoreDelivery
from marketplace.integrations.orders import StoreOrders
from marketplace.integrations.purchases import StorePurchases
from marketplace.integrations.settlements import StoreSettlements
from marketplace.integrations.support import SupportDesk
from marketplace.integrations.workshop import Workshop
from marketplace.modules.artwork.application.service import AccessDenied as ArtworkDenied
from marketplace.modules.artwork.application.service import Artwork
from marketplace.modules.artwork.domain.proofs import (
    ApprovalConflict,
    InvalidTag,
    MissingTag,
    StaleProof,
)
from marketplace.modules.artwork.presentation.http import install_artwork
from marketplace.modules.campaigns.application.ports import Desk
from marketplace.modules.campaigns.application.service import CampaignService
from marketplace.modules.campaigns.domain.roster import NumberTaken
from marketplace.modules.campaigns.domain.window import CampaignConflict, CampaignDenied
from marketplace.modules.campaigns.infrastructure.postgres import CampaignJournal
from marketplace.modules.campaigns.infrastructure.roster import Roster
from marketplace.modules.campaigns.presentation.http import install_campaigns
from marketplace.modules.commerce.application.carts import Carts
from marketplace.modules.commerce.application.catalog import CatalogDenied, CatalogService
from marketplace.modules.commerce.application.marketplace import Marketplace
from marketplace.modules.commerce.application.orders import DirectSales, MissingOrder
from marketplace.modules.commerce.application.purchases import (
    BuyerDenied,
    Purchases,
    ReusedOperation,
)
from marketplace.modules.commerce.domain.cart import CartConflict, InvalidCart
from marketplace.modules.commerce.domain.catalog import CatalogConflict, InvalidCatalog
from marketplace.modules.commerce.domain.order import OrderConflict
from marketplace.modules.commerce.domain.purchase import InvalidSelection, OfferChanged
from marketplace.modules.commerce.infrastructure.carts import CartRepository
from marketplace.modules.commerce.infrastructure.catalog import CatalogRepository
from marketplace.modules.commerce.infrastructure.orders import OrderRepository
from marketplace.modules.commerce.infrastructure.postgres import PurchaseRepository
from marketplace.modules.commerce.presentation.carts import install_carts
from marketplace.modules.commerce.presentation.catalog import CatalogClosed, install_catalog
from marketplace.modules.commerce.presentation.marketplace import install_marketplace
from marketplace.modules.commerce.presentation.orders import install_orders
from marketplace.modules.commerce.presentation.purchases import PurchasesClosed, install_purchases
from marketplace.modules.fulfillment.application.service import Fulfillment
from marketplace.modules.fulfillment.presentation.http import install_fulfillment
from marketplace.modules.fulfillment.public import DeliveryConflict, DeliveryDenied
from marketplace.modules.inventory.public import CapacityConflict, StockConflict
from marketplace.modules.payments.presentation.settlements import install_settlements
from marketplace.modules.payments.public import FinanceConflict, SettlementDenied
from marketplace.modules.platform.application.enrollment import Enrollment
from marketplace.modules.platform.application.listings import Listings
from marketplace.modules.platform.application.moderation import Moderation
from marketplace.modules.platform.application.ratings import Ratings
from marketplace.modules.platform.application.recovery import Recoveries
from marketplace.modules.platform.application.sellers import Sellers
from marketplace.modules.platform.application.stores import Stores
from marketplace.modules.platform.application.team_keys import TeamKeys
from marketplace.modules.platform.domain.listings import InvalidDecision
from marketplace.modules.platform.domain.ratings import InvalidRating
from marketplace.modules.platform.infrastructure.enrollment import PendingOwners, PendingTeam
from marketplace.modules.platform.infrastructure.mail import LocalInbox
from marketplace.modules.platform.infrastructure.moderation import ModerationJournal
from marketplace.modules.platform.infrastructure.passkeys import Passkeys
from marketplace.modules.platform.infrastructure.postgres import Postgres
from marketplace.modules.platform.infrastructure.recovery import RecoveryJournal
from marketplace.modules.platform.infrastructure.sellers import SellerApplications
from marketplace.modules.platform.infrastructure.team_keys import TeamKeyJournal
from marketplace.modules.platform.presentation.enrollment import install_enrollment
from marketplace.modules.platform.presentation.http import (
    ERRORS,
    Problem,
    hostname,
    install,
    require_origin,
)
from marketplace.modules.platform.presentation.moderation import install_moderation
from marketplace.modules.platform.presentation.recovery import install_recovery
from marketplace.modules.platform.presentation.sellers import install_sellers
from marketplace.modules.platform.presentation.team_keys import install_team_keys
from marketplace.modules.platform.public import StoreAccess
from marketplace.modules.production.application.service import Factory
from marketplace.modules.production.domain.bench import Conflict as BenchConflict
from marketplace.modules.production.presentation.http import install_factory
from marketplace.modules.support.presentation.http import install_support
from marketplace.modules.support.public import (
    Service,
    SignedOut,
    SupportConflict,
    SupportDenied,
    Unavailable,
)
from marketplace.observability import classify, journey, signals

from .database import database
from .openapi import contract

engine = database("grade_app", "DB_PASSWORD")


class PlatformAPI(FastAPI):
    def openapi(self) -> dict[str, Any]:
        return contract(self)


app = PlatformAPI(title="Grade Onze", version="0.20.1")
environment = os.getenv("ENVIRONMENT")
local = environment == "development"
postgres = Postgres(engine)
stores = Stores(postgres.transaction)
ERRORS.update(
    {
        SettlementDenied: (403, "settlement_denied", "Sem autorização para consultar repasses."),
        SignedOut: (401, "support_session", "Entre novamente na central."),
        SupportDenied: (403, "support_denied", "Confira sua autorização para este atendimento."),
        Unavailable: (404, "support_unavailable", "Atendimento indisponível."),
        SupportConflict: (
            409,
            "support_conflict",
            "Confira a situação do atendimento e do recebimento.",
        ),
        DeliveryConflict: (
            409,
            "fulfillment_conflict",
            "Confira a remessa e a situação das peças.",
        ),
        DeliveryDenied: (403, "fulfillment_denied", "Sem autorização para esta remessa."),
        MissingTag: (428, "revision_required", "Informe a revisão em If-Match."),
        InvalidTag: (400, "unsupported_revision", "Use uma única etiqueta em If-Match."),
        StaleProof: (412, "outdated", "A prova ou a grade mudou. Confira de novo."),
        ArtworkDenied: (403, "artwork_denied", "Apenas a pessoa responsável pode decidir."),
        ApprovalConflict: (409, "artwork_conflict", "Confira as provas, quantidades e revisões."),
        CapacityConflict: (409, "capacity_conflict", "Confira material e vagas da bancada."),
        BenchConflict: (
            409,
            "bench_conflict",
            "Confira a autorização, a revisão e as peças da ordem.",
        ),
        CampaignDenied: (403, "campaign_denied", "Sem acesso à campanha nesta loja."),
        CampaignConflict: (409, "campaign_conflict", "Confira a inscrição e a versão da proposta."),
        NumberTaken: (409, "number_taken", "Esse número já foi escolhido. Escolha outro."),
        MissingOrder: (404, "order_missing", "Pedido indisponível nesta loja."),
        OrderConflict: (409, "order_conflict", "Confira o pedido, os itens e o valor atual."),
        FinanceConflict: (409, "finance_conflict", "Confira o saldo e a situação da tentativa."),
        StockConflict: (409, "stock_conflict", "A quantidade disponível mudou. Confira a grade."),
        CartConflict: (409, "cart_conflict", "O carrinho mudou. Confira os itens e o total."),
        InvalidCart: (422, "invalid_cart", "Confira a peça, a estampa e as condições."),
        CatalogDenied: (403, "catalog_denied", "Sem acesso ao catálogo desta loja."),
        CatalogConflict: (409, "catalog_conflict", "Confira a revisão atual do catálogo."),
        InvalidRating: (422, "invalid_rating", "Confira a nota, a ação e o motivo da revisão."),
        InvalidDecision: (
            422,
            "invalid_listing",
            "Confira a oferta, a ação e o motivo da revisão.",
        ),
        InvalidCatalog: (422, "invalid_catalog", "Confira os dados da oferta e a ação escolhida."),
        CatalogClosed: (404, "catalog_closed", "Catálogo indisponível."),
        BuyerDenied: (403, "buyer_denied", "Sem acesso a compras nesta loja."),
        ReusedOperation: (409, "purchase_conflict", "Esta referência já identifica outra compra."),
        OfferChanged: (409, "offer_changed", "A oferta mudou. Revise a camisa e o preço."),
        InvalidSelection: (422, "invalid_selection", "Confira o tamanho e a quantidade."),
        PurchasesClosed: (404, "purchases_closed", "Compra de teste indisponível."),
    }
)
install(app, stores, local=local)
install_enrollment(
    app,
    Enrollment(PendingOwners(engine), postgres.hasher.hash),
    Enrollment(PendingTeam(engine), postgres.hasher.hash),
    local=local,
)
central = os.getenv("MARKETPLACE_HOST", "")
testing = environment in {"development", "test"}
access = StoreAccess(postgres)
catalog_store = StoreCatalog(engine, access, CatalogRepository)
install_catalog(
    app,
    CatalogService(catalog_store.transaction),
    enabled=testing and central == "central.localhost",
    cookie="grade_dev" if local else "__Host-grade",
    host=hostname,
    mutation_host=lambda request: require_origin(request, local=local),
    problem=Problem,
)
purchase_store = StorePurchases(engine, access, PurchaseRepository)
install_purchases(
    app,
    Purchases(purchase_store.transaction),
    enabled=testing and central == "central.localhost",
    cookie="grade_dev" if local else "__Host-grade",
    host=hostname,
    mutation_host=lambda request: require_origin(request, local=local),
    problem=Problem,
)
cart_store = StoreCarts(engine, access, CartRepository)
install_marketplace(
    app,
    Marketplace(("aurora.localhost", "mare.localhost"), cart_store.shelf),
    central=central,
    enabled=testing and central == "central.localhost",
    host=hostname,
    problem=Problem,
)
install_carts(
    app,
    Carts(cart_store.transaction),
    enabled=testing and central == "central.localhost",
    cookie="grade_dev" if local else "__Host-grade",
    host=hostname,
    mutation_host=lambda request: require_origin(request, local=local),
    problem=Problem,
)
campaign_store = StoreCampaigns(
    engine,
    access,
    lambda db, shop, campaign, payments: Desk(
        CampaignJournal(db, shop, campaign), Roster(db, shop, campaign), payments
    ),
)
workshop = Workshop(campaign_store)


def workshop_user(request: Request, csrf: str) -> tuple[str, str, str]:
    write = request.method == "POST"
    if (
        not testing
        or central != "central.localhost"
        or len(request.headers.getlist("x-csrf-token")) != 1
        or (write and len(request.headers.getlist("idempotency-key")) != 1)
    ):
        raise CampaignDenied
    host = require_origin(request, local=local) if write else hostname(request)
    return host, request.cookies.get("grade_dev" if local else "__Host-grade", ""), csrf


def support_origin(request: Request) -> None:
    if not testing or central != "central.localhost" or hostname(request) != central:
        raise Unavailable
    if request.method != "GET":
        require_origin(request, local=local)


install_settlements(app, StoreSettlements(engine, access), workshop_user, Problem)
install_support(app, Service(SupportDesk(engine).transaction), support_origin, Problem, local=local)
install_fulfillment(
    app, Fulfillment(StoreDelivery(engine, access).transaction), workshop_user, Problem
)
install_artwork(app, Artwork(workshop.studio), workshop_user, Problem)
install_factory(app, Factory(workshop.factory), workshop_user, Problem)
install_campaigns(
    app,
    CampaignService(campaign_store.transaction),
    enabled=testing and central == "central.localhost",
    cookie="grade_dev" if local else "__Host-grade",
    host=hostname,
    mutation_host=lambda request: require_origin(request, local=local),
    problem=Problem,
)
install_orders(
    app,
    DirectSales(StoreOrders(engine, access, OrderRepository, CartRepository).transaction),
    enabled=testing and central == "central.localhost",
    cookie="grade_dev" if local else "__Host-grade",
    host=hostname,
    mutation_host=lambda request: require_origin(request, local=local),
    problem=Problem,
)
moderation_journal = ModerationJournal(engine)
moderation_keys = Passkeys("Moderação")
install_moderation(
    app,
    Moderation(moderation_journal.transaction, moderation_keys),
    Listings(moderation_journal.transaction, moderation_keys),
    Ratings(moderation_journal.transaction, moderation_keys),
    local=local,
    enabled=testing and central == "central.localhost",
)
team_journal = TeamKeyJournal(postgres)
install_team_keys(
    app,
    TeamKeys(team_journal.transaction, Passkeys(), team_journal.write),
    local=local,
    enabled=testing and central == "central.localhost",
)
install_recovery(
    app,
    Recoveries(RecoveryJournal(engine), LocalInbox() if testing else None, postgres.hasher.hash),
    stores,
    local=local,
)
install_sellers(
    app,
    Sellers(
        central,
        SellerApplications(engine).transaction,
        LocalInbox() if testing and central == "central.localhost" else None,
    ),
    local=local,
    testing=testing,
)


@app.middleware("http")
async def privacy(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    with signals.attempt(journey(request.method, request.scope["path"])) as attempt:
        response = await call_next(request)
        attempt.result = classify(response.status_code)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.get("/ready", include_in_schema=False)
def ready() -> dict[str, bool]:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1 FROM active_hosts LIMIT 1"))
    return {"ready": True}
