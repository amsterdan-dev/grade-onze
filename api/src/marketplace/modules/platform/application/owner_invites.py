from dataclasses import dataclass, field
from hashlib import sha256
from secrets import token_urlsafe
from typing import Protocol
from uuid import UUID

from .sellers import DeliveryUnavailable


class InviteUnavailable(Exception):
    pass


class InviteLimited(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Dispatch:
    identifier: UUID
    recipient: str = field(repr=False)


class InvitationRegister(Protocol):
    def issue(self, protocol: UUID, address: str, proof: bytes) -> Dispatch: ...
    def revoke(self, protocol: UUID, address: str, delivery: UUID | None) -> bool: ...


class OwnerMailbox(Protocol):
    def invite(self, recipient: str, address: str, code: str) -> None: ...


class Invitations:
    def __init__(
        self, register: InvitationRegister, mailbox: OwnerMailbox, hosts: frozenset[str]
    ) -> None:
        self.register = register
        self.mailbox = mailbox
        self.hosts = hosts

    def send(self, protocol: UUID, address: str) -> None:
        if address not in self.hosts:
            raise InviteUnavailable
        code = token_urlsafe(32)
        dispatch = self.register.issue(protocol, address, sha256(code.encode()).digest())
        # SMTP runs after commit. A slow failure must not cancel a later invitation.
        try:
            self.mailbox.invite(dispatch.recipient, address, code)
        except DeliveryUnavailable:
            self.register.revoke(protocol, address, dispatch.identifier)
            raise

    def revoke(self, protocol: UUID, address: str) -> bool:
        # An operator may need to revoke after removing a host from the allowlist.
        return self.register.revoke(protocol, address, None)
