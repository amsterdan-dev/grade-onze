from dataclasses import dataclass, field
from hashlib import sha256
from secrets import token_urlsafe
from typing import Protocol
from uuid import UUID

from email_validator import EmailNotValidError, validate_email

from .owner_invites import InviteUnavailable
from .sellers import DeliveryUnavailable


@dataclass(frozen=True, slots=True)
class TeamTarget:
    protocol: UUID
    host: str
    email: str = field(repr=False)

    def __post_init__(self) -> None:
        value = self.email.strip().lower()
        if not value.isascii() or not value.endswith(".test"):
            raise InviteUnavailable
        try:
            mailbox = validate_email(value, check_deliverability=False, test_environment=True)
        except EmailNotValidError:
            raise InviteUnavailable from None
        object.__setattr__(self, "email", mailbox.normalized)


class TeamRegister(Protocol):
    def issue(self, to: TeamTarget, proof: bytes) -> UUID: ...
    def revoke(self, to: TeamTarget, delivery: UUID | None) -> bool: ...


class TeamMailbox(Protocol):
    def invite_team(self, recipient: str, address: str, code: str) -> None: ...


class TeamInvitations:
    def __init__(self, register: TeamRegister, mailbox: TeamMailbox, hosts: frozenset[str]) -> None:
        self.register = register
        self.mailbox = mailbox
        self.hosts = hosts

    def send(self, to: TeamTarget) -> None:
        if to.host not in self.hosts:
            raise InviteUnavailable
        code = token_urlsafe(32)
        delivery = self.register.issue(to, sha256(code.encode()).digest())
        try:
            self.mailbox.invite_team(to.email, to.host, code)
        except DeliveryUnavailable:
            self.register.revoke(to, delivery)
            raise

    def revoke(self, to: TeamTarget) -> bool:
        return self.register.revoke(to, None)
