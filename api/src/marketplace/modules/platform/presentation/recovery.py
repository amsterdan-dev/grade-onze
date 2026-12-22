import logging
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, FastAPI, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from ..application.recovery import Recoveries
from ..application.stores import Stores, UnknownStore
from .http import Problem, require_origin


class RecoveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: SecretStr = Field(min_length=3, max_length=254)


class RecoveryReceipt(BaseModel):
    status: Literal["accepted"] = "accepted"


class PasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: SecretStr = Field(
        min_length=43, max_length=43, json_schema_extra={"pattern": "^[A-Za-z0-9_-]{43}$"}
    )
    password: SecretStr = Field(min_length=15, max_length=128)


def install_recovery(app: FastAPI, service: Recoveries, stores: Stores, *, local: bool) -> None:
    router = APIRouter(prefix="/api", tags=["platform"])

    def deliver(host: str, contact: SecretStr) -> None:
        try:
            service.request(host, contact.get_secret_value())
        except UnknownStore:
            # The store may be suspended between the response and execution.
            return
        except Exception:
            # An asynchronous failure cannot change the response or expose the contact.
            logging.getLogger(__name__).error("Processamento da recuperação indisponível.")

    @router.post(
        "/password-recovery-requests",
        operation_id="requestPasswordRecovery",
        status_code=202,
        responses={i: {"model": Problem} for i in (403, 404, 422)},
        description="Recebe a solicitação sem confirmar se o contato possui uma conta.",
    )
    def request_code(
        request: Request, body: RecoveryRequest, tasks: BackgroundTasks
    ) -> RecoveryReceipt:
        host = require_origin(request, local=local)
        service.require_enabled()
        stores.storefront(host)
        tasks.add_task(deliver, host, body.email)
        return RecoveryReceipt()

    @router.post(
        "/password-resets",
        operation_id="resetPassword",
        status_code=204,
        responses={i: {"model": Problem} for i in (403, 404, 422)},
        description="Substitui a senha e encerra as sessões do vínculo na loja.",
    )
    def reset(request: Request, body: PasswordReset) -> Response:
        service.reset(
            require_origin(request, local=local),
            body.code.get_secret_value(),
            body.password.get_secret_value(),
        )
        return Response(status_code=204)

    app.include_router(router)
