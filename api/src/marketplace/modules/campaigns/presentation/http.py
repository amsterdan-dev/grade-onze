from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from ..application.service import CampaignService, Credentials
from ..domain.window import CampaignDenied

type Token = Annotated[str, Header()]
type OperationKey = Annotated[UUID, Header()]
type Label = Annotated[str, Field(min_length=2, max_length=60)]
type Cents = Annotated[int, Field(strict=True, ge=1, le=1000000)]
type Revision = Annotated[int, Field(strict=True, ge=0, le=9007199254740991)]
type Address = Annotated[str, Field(max_length=120, pattern=r"^[a-z0-9._+-]+@[a-z0-9.-]+\.test$")]
type ShirtSize = Literal["P", "M", "G", "GG"]
type PlayingRole = Literal["player", "keeper"]
type ProfileName = Literal["shirts", "kit"]
# Preserve the commercial phase type exported by the 0.16 contract.
type Phase = Literal["draft", "open", "review", "refunding", "cancelled"]


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CampaignProposal(StrictInput):
    art_policy: Literal["group", "joint"] = "joint"
    team: Label
    captain_email: Address
    closes_at: AwareDatetime
    model: Label
    profile: ProfileName
    exclusive: bool = Field(strict=True)
    minimum: int = Field(strict=True, ge=1, le=99)
    prices: dict[str, Cents]
    art: dict[str, Label]

    @model_validator(mode="after")
    def groups(self) -> Self:
        required = {"kit"} if self.profile == "kit" else {"blue", "white"}
        if self.prices.keys() != required or self.art.keys() != required:
            raise ValueError("Cada grupo exige preço e arte.")
        return self


class UniformChoice(StrictInput):
    name: str = Field(min_length=1, max_length=60)
    role: PlayingRole
    number: int = Field(strict=True, ge=1, le=99)
    sizes: dict[str, ShirtSize]


class UniformRequest(StrictInput):
    registration_id: UUID
    revision: Revision
    choice: UniformChoice


class CampaignAction(StrictInput):
    action: Literal[
        "accept",
        "revise",
        "invite",
        "join",
        "revoke",
        "release",
        "order",
        "event",
        "adjust",
        "close",
    ]
    registration_id: UUID | None = None
    revision: Revision | None = None
    email: Address | None = None
    invitation_id: UUID | None = None
    proposal: CampaignProposal | None = None
    amount_cents: Cents | None = None
    line_id: UUID | None = None
    event: (
        Literal[
            "issue",
            "timeout",
            "capture",
            "expire",
            "refund",
            "fail_refund",
            "refund_timeout",
            "retry",
            "dispute",
            "release_dispute",
            "reconcile",
            "excess",
        ]
        | None
    ) = None
    adjustment_id: UUID | None = None

    @model_validator(mode="after")
    def arguments(self) -> Self:
        required = {
            "accept": {"revision"},
            "revise": {"revision", "proposal"},
            "invite": {"email"},
            "revoke": {"invitation_id"},
            "release": {"registration_id", "revision"},
            "order": {"registration_id", "revision"},
            "event": {"registration_id", "event"},
            "adjust": {"registration_id", "amount_cents"},
        }.get(self.action, set())
        optional = {"event": {"adjustment_id"}, "adjust": {"line_id"}, "join": {"invitation_id"}}
        keys = set(self.model_dump(exclude_none=True)) - {"action"}
        if not required <= keys <= required | optional.get(self.action, set()):
            raise ValueError("Confira os campos da operação.")
        return self


class CampaignChoice(BaseModel):
    id: UUID
    team: str
    registration_id: UUID | None


class CreationBrief(BaseModel):
    id: UUID
    team: str
    model: str
    grid_revision: int
    art_policy: Literal["joint", "group"]


class CampaignDirectory(BaseModel):
    creations: list[CreationBrief] = Field(default_factory=list)
    editor: bool
    items: list[CampaignChoice]


class CampaignSeat(BaseModel):
    number: int
    role: PlayingRole
    mine: bool


class CampaignFollowUp(BaseModel):
    seat: int = Field(ge=1)
    number: int | None
    next_step: Literal["choose_uniform", "place_order", "check_order", "store_review"]


class CampaignInvitation(BaseModel):
    id: UUID
    sent_at: datetime


class CampaignLog(BaseModel):
    action: str
    happened_at: datetime


class CampaignAdjustment(BaseModel):
    id: UUID
    reason: Literal["cancel", "discount", "undeliverable", "excess"]
    status: Literal["queued", "uncertain", "refunded", "failed"]
    line_id: UUID | None
    amount_cents: int


class CampaignPayment(BaseModel):
    order_id: UUID
    status: Literal[
        "queued", "pending", "uncertain", "failed", "paid", "expired", "held", "resolution"
    ]
    total_cents: int
    captured_cents: int
    refunded_cents: int
    pending_cents: int
    available_cents: int
    disputed_cents: int
    excess_cents: int
    adjustments: list[CampaignAdjustment]


class CampaignLine(BaseModel):
    id: UUID
    group: Literal["blue", "white", "kit"]
    unit_cents: int
    cancelled: bool


class CampaignReceipt(BaseModel):
    member_id: UUID
    number: int | None
    paid: bool
    can_issue: bool
    lines: list[CampaignLine]
    payment: CampaignPayment


class CampaignView(CampaignChoice):
    art_policy: Literal["group", "joint"]
    model: str
    profile: ProfileName
    phase: Phase
    in_production: bool = Field(
        description="Ordem emitida. Consulte a bancada para confirmar a autorização de corte."
    )
    exclusive: bool
    closes_at: datetime
    accepted_at: datetime | None
    revision: int
    grid_revision: int
    minimum: int
    prices: dict[str, int]
    art: dict[str, str]
    counts: dict[str, int]
    missing: dict[str, int]
    sizes: dict[str, dict[str, int]]
    available_numbers: list[int]
    roster: list[CampaignSeat]
    follow_up: list[CampaignFollowUp] = Field(default_factory=list)
    member_revision: int
    choice: UniformChoice | None
    ordered: bool
    editor: bool
    captain: bool
    invited: bool
    invitation_id: UUID | None
    expired: bool
    blocked: bool
    history: list[CampaignLog]
    invitations: list[CampaignInvitation]
    receipts: list[CampaignReceipt]


def install_campaigns(
    app: FastAPI,
    service: CampaignService,
    *,
    enabled: bool,
    cookie: str,
    host: Callable[[Request], str],
    mutation_host: Callable[[Request], str],
    problem: type[BaseModel],
) -> None:
    router = APIRouter(prefix="/api/campaigns", tags=["campaigns"])
    errors: dict[int | str, dict[str, object]] = {
        code: {"model": problem} for code in (401, 403, 404, 409, 422)
    }

    def user(request: Request, csrf: str) -> Credentials:
        write = request.method == "POST"
        if (
            not enabled
            or len(request.headers.getlist("x-csrf-token")) != 1
            or (write and len(request.headers.getlist("idempotency-key")) != 1)
        ):
            raise CampaignDenied
        return Credentials(
            (mutation_host if write else host)(request), request.cookies.get(cookie, ""), csrf
        )

    @router.get("", operation_id="listCampaigns", responses=errors)
    def directory(request: Request, x_csrf_token: Token) -> CampaignDirectory:
        return CampaignDirectory.model_validate(service.read(user(request, x_csrf_token)))

    @router.get("/{campaign_id}", operation_id="readCampaign", responses=errors)
    def detail(request: Request, campaign_id: UUID, x_csrf_token: Token) -> CampaignView:
        return CampaignView.model_validate(service.read(user(request, x_csrf_token), campaign_id))

    @router.post("", operation_id="createCampaign", responses=errors)
    def create(
        request: Request, body: CampaignProposal, x_csrf_token: Token, idempotency_key: OperationKey
    ) -> CampaignView:
        return CampaignView.model_validate(
            service.change(
                user(request, x_csrf_token),
                idempotency_key,
                None,
                "create",
                {"proposal": body.model_dump(mode="json")},
            )
        )

    @router.post("/{campaign_id}/uniform", operation_id="chooseUniform", responses=errors)
    def uniform(
        request: Request,
        campaign_id: UUID,
        body: UniformRequest,
        x_csrf_token: Token,
        idempotency_key: OperationKey,
    ) -> CampaignView:
        return CampaignView.model_validate(
            service.change(
                user(request, x_csrf_token),
                idempotency_key,
                campaign_id,
                "uniform",
                body.model_dump(mode="json"),
            )
        )

    @router.post("/{campaign_id}/actions", operation_id="actOnCampaign", responses=errors)
    def act(
        request: Request,
        campaign_id: UUID,
        body: CampaignAction,
        x_csrf_token: Token,
        idempotency_key: OperationKey,
    ) -> CampaignView:
        return CampaignView.model_validate(
            service.change(
                user(request, x_csrf_token),
                idempotency_key,
                campaign_id,
                body.action,
                body.model_dump(mode="json", exclude_none=True),
            )
        )

    app.include_router(router)
