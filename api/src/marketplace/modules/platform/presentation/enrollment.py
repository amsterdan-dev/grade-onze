from fastapi import APIRouter, FastAPI, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from ..application.enrollment import Enrollment
from .http import Problem, require_origin


class OwnerEnrollment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: SecretStr = Field(
        min_length=43, max_length=43, json_schema_extra={"pattern": "^[A-Za-z0-9_-]{43}$"}
    )
    password: SecretStr = Field(min_length=15, max_length=128)


class TeamEnrollment(OwnerEnrollment):
    """Primeiro acesso da equipe, sem escolha de papel ou endereço de contato."""


def install_enrollment(app: FastAPI, service: Enrollment, team: Enrollment, *, local: bool) -> None:
    router = APIRouter(prefix="/api", tags=["platform"])

    @router.post(
        "/owner-enrollments",
        operation_id="acceptOwnerInvite",
        status_code=204,
        description=(
            "Aceita o convite no host da loja. A titular entra separadamente para consulta."
        ),
        responses={i: {"model": Problem} for i in (403, 404, 422)},
    )
    def accept(request: Request, body: OwnerEnrollment) -> Response:
        service.accept(
            require_origin(request, local=local),
            body.code.get_secret_value(),
            body.password.get_secret_value(),
        )
        return Response(status_code=204)

    @router.post(
        "/team-enrollments",
        operation_id="acceptTeamInvite",
        status_code=204,
        description="Aceita o convite de equipe para consulta. A entrada é separada.",
        responses={i: {"model": Problem} for i in (403, 404, 422)},
    )
    def join(request: Request, body: TeamEnrollment) -> Response:
        team.accept(
            require_origin(request, local=local),
            body.code.get_secret_value(),
            body.password.get_secret_value(),
        )
        return Response(status_code=204)

    app.include_router(router)
