from dataclasses import dataclass
from enum import StrEnum
from typing import assert_never


class Reason(StrEnum):
    COMMERCIAL = "commercial"
    SECURITY = "security"


class Support(StrEnum):
    AUTHENTICATED_OWNER = "authenticated_owner"
    VERIFIED_CASE = "verified_case"


class Charge(StrEnum):
    NOT_ISSUED = "not_issued"
    ISSUED = "issued"
    EXPIRATION_PENDING = "expiration_pending"
    EXPIRED_UNPAID = "expired_unpaid"
    CAPTURED = "captured"


class ChargeDecision(StrEnum):
    HOLD = "hold"
    HIDE_AND_RECONCILE = "hide_and_reconcile"
    REQUEST_EXPIRATION = "request_expiration"
    RECONCILE = "reconcile"
    RELEASE_IF_DUE = "release_if_due"
    RECORD_AND_REVIEW = "record_and_review"


@dataclass(frozen=True, slots=True)
class Suspension:
    reason: Reason

    @property
    def support(self) -> Support:
        if self.reason is Reason.COMMERCIAL:
            return Support.AUTHENTICATED_OWNER
        return Support.VERIFIED_CASE

    def payment(self, state: Charge) -> ChargeDecision:
        """Instructions for an existing order. No result authorizes a new charge."""
        match state:
            case Charge.NOT_ISSUED:
                return ChargeDecision.HOLD
            case Charge.ISSUED:
                if self.reason is Reason.COMMERCIAL:
                    return ChargeDecision.HIDE_AND_RECONCILE
                return ChargeDecision.REQUEST_EXPIRATION
            case Charge.EXPIRATION_PENDING:
                return ChargeDecision.RECONCILE
            case Charge.EXPIRED_UNPAID:
                return ChargeDecision.RELEASE_IF_DUE
            case Charge.CAPTURED:
                return ChargeDecision.RECORD_AND_REVIEW
        assert_never(state)
