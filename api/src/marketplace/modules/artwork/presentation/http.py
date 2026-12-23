from collections.abc import Callable
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ..application.port import Service

type Identity = Callable[[Request, str], tuple[str, str, str]]
type Token = Annotated[str, Header()]
type Key = Annotated[UUID, Header()]
type Count = Annotated[int, Field(strict=True, ge=0, le=9007199254740991)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ArtScope(Input):
    id: UUID
    group: Literal["blue", "white", "kit"]
    revision: Count
    quantity: Count


class ArtCommand(Input):
    action: Literal["publish", "approve"]
    grid_revision: Count
    proofs: list[ArtScope] = Field(min_length=1, max_length=2)
    sponsor: str | None = Field(
        default=None, min_length=2, max_length=36, pattern=r"^[^\x00-\x1f\x7f-\x9f]+$"
    )


class ArtReceipt(BaseModel):
    action: str
    grid_revision: int
    proofs: list[ArtScope]
    replay: bool


class ArtProof(BaseModel):
    id: UUID
    group: str
    revision: int
    grid_revision: int
    sponsor: str
    title: str
    front: str
    back: str
    description: str
    description_revision: int
    description_grid_revision: int
    description_proof_id: UUID
    description_sponsor: str
    approved: bool
    author_is_captain: bool


class ArtBoard(BaseModel):
    released: bool
    order_revision: int
    campaign_id: UUID
    grid_revision: int
    policy: Literal["group", "joint"]
    counts: dict[str, int]
    sizes: dict[str, dict[str, int]]
    proofs: list[ArtProof]


def install_artwork(
    app: FastAPI, service: Service, user: Identity, problem: type[BaseModel]
) -> None:
    router = APIRouter(prefix="/api/campaigns/{campaign_id}", tags=["artwork"])
    errors: dict[int | str, dict[str, object]] = {
        code: {"model": problem} for code in (401, 403, 404, 409, 422)
    }

    @router.get(
        "/artwork",
        operation_id="readArtwork",
        responses={
            **errors,
            200: {
                "headers": {
                    "ETag": {
                        "schema": {"type": "string"},
                        "description": "Revisão forte da arte, da grade e dos aceites.",
                    }
                }
            },
        },
    )
    def read(
        request: Request, response: Response, campaign_id: UUID, x_csrf_token: Token
    ) -> ArtBoard:
        board, tag = service.read(user(request, x_csrf_token), campaign_id)
        response.headers["ETag"] = tag
        return ArtBoard.model_validate(board)

    @router.post(
        "/artwork",
        operation_id="changeArtwork",
        responses={**errors, **{code: {"model": problem} for code in (400, 412, 428)}},
    )
    def change(
        request: Request,
        campaign_id: UUID,
        body: ArtCommand,
        x_csrf_token: Token,
        idempotency_key: Key,
        if_match: Annotated[
            str | None,
            Header(
                description="Etiqueta forte da prova e da grade. Sem curinga nem lista.",
                examples=['"art-0123456789abcdef"'],
            ),
        ] = None,
    ) -> ArtReceipt:
        tags = request.headers.getlist("if-match")
        tag = if_match if len(tags) <= 1 else ",".join(tags)
        receipt = service.change(
            user(request, x_csrf_token),
            campaign_id,
            idempotency_key,
            body.model_dump(mode="json", exclude_none=True),
            tag,
        )
        return ArtReceipt.model_validate(receipt)

    app.include_router(router)
