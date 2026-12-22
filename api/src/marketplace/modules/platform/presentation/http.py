import re
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from ..application.enrollment import InvalidInvite
from ..application.recovery import InvalidRecovery
from ..application.sellers import (
    AddressUnavailable,
    AlreadyVerified,
    ConfirmationInvalid,
    DeliveryUnavailable,
    IntakeLimited,
    VerificationLimited,
)
from ..application.stores import (
    AccessDenied,
    Edit,
    KeyConflict,
    LoginRequired,
    Stores,
    UnknownStore,
)
from ..domain.password import WeakPassword
from ..domain.seller import InvalidLabel
from ..domain.store import InvalidName, Outdated, Store


class Problem(BaseModel):
    type: str
    title: str
    status: int
    code: str
    trace_id: UUID


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=256)


class SessionInfo(BaseModel):
    csrf: str


class SessionContext(SessionInfo):
    host: str
    role: Literal["editor", "viewer"]


class Name(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)


class Settings(Name):
    revision: int


class InvalidContact(Exception):
    pass


class MissingTag(Exception):
    pass


class InvalidTag(Exception):
    pass


ERRORS: dict[type[Exception], tuple[int, str, str]] = {
    MissingTag: (428, "revision_required", "Informe a revisão em If-Match."),
    InvalidTag: (400, "unsupported_revision", "Use uma única etiqueta em If-Match."),
    Outdated: (412, "outdated", "A revisão mudou. Confira a loja novamente."),
    AccessDenied: (403, "forbidden", "Acesso negado."),
    LoginRequired: (401, "login_required", "Entre na loja para continuar."),
    UnknownStore: (404, "unknown_store", "Loja indisponível."),
    InvalidName: (422, "invalid_name", "Confira o nome da loja."),
    RequestValidationError: (422, "invalid_input", "Confira os campos enviados."),
    InvalidLabel: (422, "invalid_label", "Escolha outro endereço para a loja."),
    InvalidContact: (422, "invalid_contact", "Confira o e-mail de contato."),
    AddressUnavailable: (409, "address_unavailable", "Escolha outro endereço para a loja."),
    IntakeLimited: (429, "intake_limited", "Aguarde 15 minutos antes de tentar novamente."),
    ConfirmationInvalid: (422, "invalid_confirmation", "Protocolo ou código inválido ou vencido."),
    AlreadyVerified: (
        409,
        "contact_verified",
        "Este contato já foi confirmado. Aguarde a análise.",
    ),
    VerificationLimited: (
        429,
        "verification_limited",
        "Aguarde um minuto entre envios. O limite é de três em 15 minutos.",
    ),
    DeliveryUnavailable: (
        503,
        "delivery_unavailable",
        "Envio indisponível. Confira a caixa de entrada antes de tentar novamente.",
    ),
    InvalidRecovery: (422, "invalid_recovery", "Código inválido, vencido ou já utilizado."),
    InvalidInvite: (422, "invalid_invite", "Convite inválido, vencido ou já utilizado."),
    WeakPassword: (422, "weak_password", "Escolha uma frase mais longa e menos previsível."),
    KeyConflict: (409, "key_conflict", "A chave já identifica outra alteração."),
}


async def problem(request: Request, error: Exception) -> JSONResponse:
    status, code, title = ERRORS[type(error)]
    data = Problem(
        type="urn:grade-onze:" + code, title=title, code=code, status=status, trace_id=uuid4()
    )
    return JSONResponse(
        data.model_dump(mode="json"),
        status_code=status,
        media_type="application/problem+json",
        headers={"Cache-Control": "no-store"},
    )


def tag_from(request: Request, value: str | None) -> str:
    if value is None:
        raise MissingTag
    value = value.strip(" \t")
    if len(request.headers.getlist("if-match")) != 1 or not re.fullmatch(
        r'(?:W/)?"[!#-~]*"', value
    ):
        raise InvalidTag
    return value


def hostname(request: Request) -> str:
    if len(request.headers.getlist("host")) != 1:
        raise UnknownStore
    authority = request.headers["host"].lower()
    if not re.fullmatch(r"[a-z0-9.-]+(?::[0-9]{1,5})?", authority):
        raise UnknownStore
    return authority.partition(":")[0]


def require_origin(request: Request, *, local: bool) -> str:
    host = hostname(request)
    scheme = "http" if local and host.endswith(".localhost") else "https"
    if request.headers.getlist("origin") != [scheme + "://" + request.headers["host"].lower()]:
        raise AccessDenied
    return host


def output(response: Response, store: Store) -> Settings:
    response.headers["ETag"] = store.tag
    return Settings(name=store.name, revision=store.revision)


def install(app: FastAPI, stores: Stores, *, local: bool) -> None:
    cookie = "grade_dev" if local else "__Host-grade"
    for exc in ERRORS:
        app.add_exception_handler(exc, problem)

    def token(request: Request) -> str:
        return request.cookies.get(cookie, "")

    router = APIRouter(prefix="/api", tags=["platform"])
    etag = {"description": "Revisão forte da loja", "schema": {"type": "string"}}
    ok = {"headers": {"ETag": etag}}
    errors: dict[int | str, dict[str, object]] = {
        i: {"model": Problem} for i in (401, 403, 404, 422)
    }

    @router.get("/storefront", operation_id="readStorefront", responses={404: {"model": Problem}})
    def storefront(request: Request) -> Name:
        return Name(name=stores.storefront(hostname(request)))

    @router.get(
        "/session",
        operation_id="readSession",
        responses={401: {"model": Problem}, 404: {"model": Problem}},
    )
    def current_session(request: Request) -> SessionContext:
        host = hostname(request)
        session = stores.current(host, token(request))
        return SessionContext(
            host=host,
            role="editor" if session.can_edit else "viewer",
            csrf=session.csrf,
        )

    @router.post("/session", operation_id="startSession", responses=errors)
    def login(request: Request, credentials: Credentials, response: Response) -> SessionInfo:
        sid, csrf = stores.login(
            require_origin(request, local=local),
            credentials.email,
            credentials.password.get_secret_value(),
            token(request),
        )
        response.set_cookie(
            cookie, sid, secure=not local, httponly=True, samesite="lax", max_age=28800, path="/"
        )
        return SessionInfo(csrf=csrf)

    @router.delete("/session", operation_id="endSession", status_code=204, responses=errors)
    def logout(
        request: Request, response: Response, x_csrf_token: Annotated[str, Header()]
    ) -> None:
        stores.logout(require_origin(request, local=local), token(request), x_csrf_token)
        response.delete_cookie(cookie, path="/", secure=not local, httponly=True, samesite="lax")

    @router.get(
        "/store",
        operation_id="readSettings",
        responses={
            **errors,
            200: {"headers": {"ETag": etag, "X-CSRF-Token": {"schema": {"type": "string"}}}},
        },
    )
    def settings(request: Request, response: Response) -> Settings:
        store, csrf = stores.settings(hostname(request), token(request))
        response.headers["X-CSRF-Token"] = csrf
        return output(response, store)

    @router.patch(
        "/store",
        operation_id="editStoreName",
        responses={**errors, 200: ok, **{i: {"model": Problem} for i in (400, 409, 412, 428)}},
    )
    def rename(
        request: Request,
        response: Response,
        body: Name,
        idempotency_key: Annotated[UUID, Header()],
        x_csrf_token: Annotated[str, Header()],
        if_match: Annotated[
            str | None,
            Header(
                description="Uma etiqueta forte da consulta. Sem listas nem curinga.",
                examples=['"store-00000000-0000-0000-0000-000000000001-1"'],
            ),
        ] = None,
    ) -> Settings:
        host = require_origin(request, local=local)
        command = Edit(idempotency_key, tag_from(request, if_match), body.name)
        return output(response, stores.rename(host, command, token(request), x_csrf_token))

    app.include_router(router)


def contract(app: FastAPI) -> dict[str, Any]:
    if app.openapi_schema is not None:
        return app.openapi_schema
    schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
    schema["components"]["securitySchemes"] = {
        "StoreSession": {"type": "apiKey", "in": "cookie", "name": "__Host-grade"},
        "ModeratorSession": {"type": "apiKey", "in": "cookie", "name": "__Host-grade-moderation"},
    }
    for path, operations in schema["paths"].items():
        for verb, operation in operations.items():
            if path in {
                "/api/store",
                "/api/team-access",
                "/api/team-roster",
                "/api/team-challenges",
                "/api/team-change-challenges",
                "/api/team-changes",
            } or (path == "/api/session" and verb in {"get", "delete"}):
                operation["security"] = [{"StoreSession": []}]
            if path in {"/api/moderation-challenges", "/api/moderation-reviews"} or (
                path == "/api/moderation-session" and verb == "delete"
            ):
                operation["security"] = [{"ModeratorSession": []}]
            for response in operation["responses"].values():
                content = response.get("content", {})
                model = content.get("application/json", {}).get("schema", {})
                if model.get("$ref") == "#/components/schemas/Problem":
                    content["application/problem+json"] = content.pop("application/json")
            for parameter in operation.get("parameters", []):
                if parameter["name"].lower() == "if-match":
                    # Missing headers are handled by us (428), not request validation (422).
                    parameter["required"] = True
                    parameter["schema"].pop("anyOf", None)
                    parameter["schema"]["type"] = "string"
    app.openapi_schema = schema
    return schema
