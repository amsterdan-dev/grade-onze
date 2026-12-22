import os
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, Request, Response
from sqlalchemy import text

from marketplace.modules.platform.application.enrollment import Enrollment
from marketplace.modules.platform.application.moderation import Moderation
from marketplace.modules.platform.application.recovery import Recoveries
from marketplace.modules.platform.application.sellers import Sellers
from marketplace.modules.platform.application.stores import Stores
from marketplace.modules.platform.application.team_keys import TeamKeys
from marketplace.modules.platform.infrastructure.enrollment import PendingOwners, PendingTeam
from marketplace.modules.platform.infrastructure.mail import LocalInbox
from marketplace.modules.platform.infrastructure.moderation import ModerationJournal
from marketplace.modules.platform.infrastructure.passkeys import Passkeys
from marketplace.modules.platform.infrastructure.postgres import Postgres
from marketplace.modules.platform.infrastructure.recovery import RecoveryJournal
from marketplace.modules.platform.infrastructure.sellers import SellerApplications
from marketplace.modules.platform.infrastructure.team_keys import TeamKeyJournal
from marketplace.modules.platform.presentation.enrollment import install_enrollment
from marketplace.modules.platform.presentation.http import contract, install
from marketplace.modules.platform.presentation.moderation import install_moderation
from marketplace.modules.platform.presentation.recovery import install_recovery
from marketplace.modules.platform.presentation.sellers import install_sellers
from marketplace.modules.platform.presentation.team_keys import install_team_keys

from .database import database

engine = database("grade_app", "DB_PASSWORD")


class PlatformAPI(FastAPI):
    def openapi(self) -> dict[str, Any]:
        return contract(self)


app = PlatformAPI(title="Grade Onze", version="0.10.0")
environment = os.getenv("ENVIRONMENT")
local = environment == "development"
postgres = Postgres(engine)
stores = Stores(postgres.transaction)
install(app, stores, local=local)
install_enrollment(
    app,
    Enrollment(PendingOwners(engine), postgres.hasher.hash),
    Enrollment(PendingTeam(engine), postgres.hasher.hash),
    local=local,
)
central = os.getenv("MARKETPLACE_HOST", "")
testing = environment in {"development", "test"}
install_moderation(
    app,
    Moderation(ModerationJournal(engine).transaction, Passkeys("Moderação")),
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
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.get("/ready", include_in_schema=False)
def ready() -> dict[str, bool]:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1 FROM active_hosts LIMIT 1"))
    return {"ready": True}
