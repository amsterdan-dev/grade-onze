import os
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, Request, Response
from sqlalchemy import text

from marketplace.modules.platform.application.sellers import Sellers
from marketplace.modules.platform.application.stores import Stores
from marketplace.modules.platform.infrastructure.postgres import Postgres
from marketplace.modules.platform.infrastructure.sellers import SellerApplications
from marketplace.modules.platform.presentation.http import contract, install
from marketplace.modules.platform.presentation.sellers import install_sellers

from .database import database

engine = database("grade_app", "DB_PASSWORD")


class PlatformAPI(FastAPI):
    def openapi(self) -> dict[str, Any]:
        return contract(self)


app = PlatformAPI(title="Grade Onze", version="0.3.0")
environment = os.getenv("ENVIRONMENT")
local = environment == "development"
install(app, Stores(Postgres(engine).transaction), local=local)
install_sellers(
    app,
    Sellers(os.getenv("MARKETPLACE_HOST", ""), SellerApplications(engine).transaction),
    local=local,
    testing=environment in {"development", "test"},
)


@app.middleware("http")
async def privacy(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.get("/ready", include_in_schema=False)
def ready() -> dict[str, bool]:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1 FROM active_hosts LIMIT 1"))
    return {"ready": True}
