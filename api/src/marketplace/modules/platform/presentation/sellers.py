from typing import Annotated, Literal
from uuid import UUID

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, FastAPI, Header, Request
from pydantic import UUID4, BaseModel, ConfigDict, Field

from ..application.sellers import Sellers
from .http import InvalidContact, Problem, hostname, require_origin


class Intake(BaseModel):
    suffix: str


class ApplicationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)
    label: str = Field(min_length=3, max_length=40)
    contact: str = Field(min_length=3, max_length=254)


class ApplicationReceipt(BaseModel):
    protocol: UUID
    address: str
    status: Literal["pending"]


def install_sellers(app: FastAPI, sellers: Sellers, *, local: bool, testing: bool) -> None:
    router = APIRouter(prefix="/api", tags=["platform"])

    @router.get(
        "/seller-intake", operation_id="readSellerIntake", responses={404: {"model": Problem}}
    )
    def intake(request: Request) -> Intake:
        return Intake(suffix=sellers.suffix(hostname(request)))

    @router.post(
        "/seller-applications",
        operation_id="applyAsSeller",
        status_code=201,
        responses={i: {"model": Problem} for i in (403, 404, 409, 422, 429)},
    )
    def apply(
        request: Request, body: ApplicationInput, idempotency_key: Annotated[UUID4, Header()]
    ) -> ApplicationReceipt:
        host = require_origin(request, local=local)
        sellers.suffix(host)
        try:
            email = validate_email(
                body.contact.strip(),
                check_deliverability=False,
                allow_smtputf8=False,
                test_environment=testing,
            ).normalized
        except EmailNotValidError as exc:
            raise InvalidContact from exc
        result = sellers.apply(host, idempotency_key, body.name, body.label, email)
        return ApplicationReceipt(
            protocol=result.protocol, address=result.address, status="pending"
        )

    app.include_router(router)
