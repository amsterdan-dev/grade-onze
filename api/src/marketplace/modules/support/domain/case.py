"""A store operator has no implicit right to inspect a support case."""

from dataclasses import dataclass
from uuid import UUID


class SupportDenied(Exception):
    pass


class SupportConflict(Exception):
    pass


class SignedOut(Exception):
    pass


class Unavailable(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Case:
    role: str
    reference: UUID | None
    state: str | None
    security: bool
    accessible: bool
    delivered: bool

    def permit(self, action: str, reference: UUID | None, *, verified: bool = False) -> None:
        if self.role == "buyer":
            if self.security or not self.accessible or action not in ("open", "rate"):
                raise SupportDenied
            if action == "open" and (reference or self.state == "open"):
                raise SupportConflict
            if action == "rate" and not self.delivered:
                raise SupportConflict
            return
        if self.role != "agent" or not reference or reference != self.reference:
            raise SupportDenied
        if action == "access":
            if self.security and not verified:
                raise SupportDenied
            return
        if not self.accessible or action not in {
            "adjust",
            "retry",
            "refund",
            "fail_refund",
            "refund_timeout",
            "reconcile",
            "resolve",
        }:
            raise SupportDenied
        if self.state != "open":
            raise SupportConflict

    def ensure_resolvable(
        self, reference: UUID, pending: int, disputed: int, *, charge: str
    ) -> None:
        self.permit("resolve", reference)
        if pending or disputed or charge != "closed":
            raise SupportConflict
