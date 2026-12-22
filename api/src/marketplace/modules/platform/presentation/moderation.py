from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ..application.listings import Listings
from ..application.moderation import Moderation
from ..application.stores import AccessDenied, UnknownStore
from ..application.team_keys import Context
from ..domain.listings import Cause, Decision, ListingQuery, Measure
from ..domain.listings import Listing as PublicListing
from ..domain.moderation import Suspension, Target
from ..domain.suspension import Reason
from .http import Credentials, Problem, SessionInfo, hostname, require_origin
from .team_keys import TeamAnswer, TeamChallenge


class ReviewTarget(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    id: UUID
    host: str = Field(min_length=1, max_length=253)
    name: str = Field(min_length=1, max_length=80)
    revision: int = Field(ge=1, le=9007199254740991, strict=True)


class SuspensionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: ReviewTarget
    reason: Reason

    def command(self) -> Suspension:
        shop = self.target
        return Suspension(Target(shop.id, shop.host, shop.name, shop.revision), self.reason)


class ModerationCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: SuspensionRequest | None = None


class ModerationAnswer(TeamAnswer):
    intent: SuspensionRequest | None = None


class ModerationReview(BaseModel):
    status: Literal["registered", "verified", "suspended"]
    stores: list[ReviewTarget]
    receipt: UUID | None


class Listing(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    store: ReviewTarget
    id: UUID
    sku: str = Field(min_length=3, max_length=48, pattern="^[A-Z0-9]+(-[A-Z0-9]+)*$")
    revision: int = Field(strict=True, ge=1, le=9007199254740991)
    name: str = Field(min_length=3, max_length=80)
    unit_cents: int = Field(strict=True, ge=1, le=9999999)
    sizes: list[str] = Field(min_length=1, max_length=4)
    held: bool = Field(strict=True)
    reason: Cause | None
    receipt: UUID | None

    def snapshot(self) -> PublicListing:
        shop = self.store
        return PublicListing(
            Target(shop.id, shop.host, shop.name, shop.revision),
            self.id,
            self.sku,
            self.revision,
            self.name,
            self.unit_cents,
            tuple(self.sizes),
            self.held,
            self.reason,
            self.receipt,
        )


class ListingDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Measure
    reason: Cause
    target: Listing

    def command(self) -> Decision:
        return Decision(self.action, self.reason, self.target.snapshot())


class ListingCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    after: Annotated[str, Field(min_length=1, max_length=302)] | None
    decision: ListingDecision | None

    def command(self) -> ListingQuery:
        return ListingQuery(self.after, self.decision.command() if self.decision else None)


class ListingAnswer(TeamAnswer):
    query: ListingCheck


class ListingReview(BaseModel):
    items: list[Listing]
    next_after: str | None
    receipt: UUID | None


def install_moderation(
    app: FastAPI, service: Moderation, listings: Listings, *, local: bool, enabled: bool
) -> None:
    router = APIRouter(prefix="/api", tags=["platform"])
    cookie = "grade_moderation_dev" if local else "__Host-grade-moderation"
    errors: dict[int | str, dict[str, object]] = {
        code: {"model": Problem} for code in (401, 403, 404, 422)
    }

    def central(request: Request) -> str:
        if not enabled or hostname(request) != "central.localhost":
            raise UnknownStore
        return require_origin(request, local=local)

    def authenticated(request: Request, csrf: str) -> Context:
        host = central(request)
        if len(request.headers.getlist("x-csrf-token")) != 1:
            raise AccessDenied
        return Context(host, request.headers["origin"], request.cookies.get(cookie, ""), csrf)

    @router.post("/moderation-session", operation_id="startModerationSession", responses=errors)
    def login(request: Request, body: Credentials, response: Response) -> SessionInfo:
        central(request)
        token, csrf = service.login(
            body.email, body.password.get_secret_value(), request.cookies.get(cookie, "")
        )
        response.set_cookie(
            cookie, token, secure=not local, httponly=True, samesite="strict", max_age=900, path="/"
        )
        return SessionInfo(csrf=csrf)

    @router.delete(
        "/moderation-session",
        operation_id="endModerationSession",
        status_code=204,
        responses=errors,
    )
    def logout(
        request: Request, response: Response, x_csrf_token: Annotated[str, Header()]
    ) -> None:
        service.logout(authenticated(request, x_csrf_token))
        response.delete_cookie(cookie, secure=not local, httponly=True, samesite="strict", path="/")

    @router.post("/moderation-challenges", operation_id="beginModerationCheck", responses=errors)
    def begin(
        request: Request, body: ModerationCheck, x_csrf_token: Annotated[str, Header()]
    ) -> TeamChallenge:
        trial, options = service.begin(
            authenticated(request, x_csrf_token), body.intent.command() if body.intent else None
        )
        return TeamChallenge(
            id=trial.id, mode="register" if trial.register else "verify", options=options
        )

    @router.post("/moderation-reviews", operation_id="completeModerationCheck", responses=errors)
    def complete(
        request: Request, body: ModerationAnswer, x_csrf_token: Annotated[str, Header()]
    ) -> ModerationReview:
        result = service.complete(
            authenticated(request, x_csrf_token),
            body.id,
            body.credential,
            body.intent.command() if body.intent else None,
        )
        if result is None:
            return ModerationReview(status="registered", stores=[], receipt=None)
        return ModerationReview(
            status="suspended" if body.intent else "verified",
            stores=[ReviewTarget.model_validate(shop) for shop in result],
            receipt=body.id if body.intent else None,
        )

    @router.post("/listing-challenges", operation_id="beginListingCheck", responses=errors)
    def listing_challenge(
        request: Request, body: ListingCheck, x_csrf_token: Annotated[str, Header()]
    ) -> TeamChallenge:
        trial, options = listings.begin(authenticated(request, x_csrf_token), body.command())
        return TeamChallenge(id=trial.id, mode="verify", options=options)

    @router.post("/listing-reviews", operation_id="completeListingCheck", responses=errors)
    def listing_review(
        request: Request, body: ListingAnswer, x_csrf_token: Annotated[str, Header()]
    ) -> ListingReview:
        result = listings.complete(
            authenticated(request, x_csrf_token), body.id, body.credential, body.query.command()
        )
        return ListingReview(
            items=[Listing.model_validate(item) for item in result.items],
            next_after=result.next_after,
            receipt=body.id if body.query.decision else None,
        )

    app.include_router(router)
