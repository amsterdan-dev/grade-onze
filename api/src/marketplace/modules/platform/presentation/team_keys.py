from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from ..application.stores import AccessDenied, UnknownStore
from ..application.team_keys import Context, Intent, TeamKeys
from ..domain.team_access import Access, Action, resulting_access
from .http import Problem, hostname, require_origin


class TeamPermission(BaseModel):
    owner: bool


class TeamPassword(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: SecretStr = Field(min_length=1, max_length=128)


class TeamChallenge(BaseModel):
    id: UUID
    mode: Literal["register", "verify"]
    options: dict[str, object]


class TeamAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    credential: dict[str, object] = Field(repr=False, json_schema_extra={"writeOnly": True})


class TeamIntent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preview: UUID = Field(repr=False)
    host: str = Field(min_length=1, max_length=253)
    recipient: str = Field(min_length=3, max_length=254, repr=False)
    action: Action

    def command(self) -> Intent:
        return Intent(self.preview, self.host, self.recipient, self.action)


class TeamChangeRequest(TeamPassword):
    intent: TeamIntent


class TeamChangeAnswer(TeamAnswer):
    intent: TeamIntent


class TeamChangeReceipt(BaseModel):
    reference: str
    access: Access


class RosterMember(BaseModel):
    preview: UUID = Field(repr=False)
    email: str
    role: Literal["editor", "viewer"]


class TeamRoster(BaseModel):
    status: Literal["registered", "verified"]
    members: list[RosterMember]


def install_team_keys(app: FastAPI, service: TeamKeys, *, local: bool, enabled: bool) -> None:
    router = APIRouter(prefix="/api", tags=["platform"])
    cookie = "grade_dev" if local else "__Host-grade"
    errors: dict[int | str, dict[str, object]] = {
        code: {"model": Problem} for code in (401, 403, 404, 422)
    }

    def require_host(request: Request) -> str:
        host = hostname(request)
        if not enabled or not host.endswith(".localhost"):
            raise UnknownStore
        return host

    def context(request: Request, csrf: str) -> Context:
        host = require_host(request)
        require_origin(request, local=local)
        if len(request.headers.getlist("x-csrf-token")) != 1:
            raise AccessDenied
        return Context(host, request.headers["origin"], request.cookies.get(cookie, ""), csrf)

    @router.get("/team-access", operation_id="readTeamAccess", responses=errors)
    def permission(request: Request) -> TeamPermission:
        return TeamPermission(
            owner=service.available(require_host(request), request.cookies.get(cookie, ""))
        )

    @router.post("/team-challenges", operation_id="beginTeamCheck", responses=errors)
    def begin(
        request: Request, body: TeamPassword, x_csrf_token: Annotated[str, Header()]
    ) -> TeamChallenge:
        trial, options = service.begin(
            context(request, x_csrf_token), body.password.get_secret_value()
        )
        return TeamChallenge(
            id=trial.id, mode="register" if trial.register else "verify", options=options
        )

    @router.post("/team-roster", operation_id="completeTeamCheck", responses=errors)
    def finish(
        request: Request, body: TeamAnswer, x_csrf_token: Annotated[str, Header()]
    ) -> TeamRoster:
        members = service.complete(context(request, x_csrf_token), body.id, body.credential)
        if members is None:
            return TeamRoster(status="registered", members=[])
        return TeamRoster(
            status="verified",
            members=[
                RosterMember(preview=member.preview, email=member.email, role=member.role)
                for member in members
            ],
        )

    @router.post("/team-change-challenges", operation_id="beginTeamChange", responses=errors)
    def start_change(
        request: Request, body: TeamChangeRequest, x_csrf_token: Annotated[str, Header()]
    ) -> TeamChallenge:
        trial, options = service.begin_change(
            context(request, x_csrf_token), body.password.get_secret_value(), body.intent.command()
        )
        return TeamChallenge(id=trial.id, mode="verify", options=options)

    @router.post("/team-changes", operation_id="completeTeamChange", responses=errors)
    def finish_change(
        request: Request, body: TeamChangeAnswer, x_csrf_token: Annotated[str, Header()]
    ) -> TeamChangeReceipt:
        receipt = service.complete_change(
            context(request, x_csrf_token), body.id, body.credential, body.intent.command()
        )
        return TeamChangeReceipt(reference=receipt, access=resulting_access(body.intent.action))

    app.include_router(router)
