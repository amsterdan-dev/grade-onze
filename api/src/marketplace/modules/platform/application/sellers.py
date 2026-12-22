import hashlib
import re
import secrets
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from ..domain.seller import Proposal
from .stores import UnknownStore


class AddressUnavailable(Exception):
    pass


class IntakeLimited(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Receipt:
    protocol: UUID
    address: str


class ConfirmationInvalid(Exception):
    pass


class AlreadyVerified(Exception):
    pass


class VerificationLimited(Exception):
    pass


class DeliveryUnavailable(Exception):
    pass


class Mailbox(Protocol):
    def send(self, recipient: str, protocol: UUID, code: str) -> None: ...


class Applications(Protocol):
    def submit(self, operation: UUID, proposal: Proposal) -> UUID: ...
    def issue(self, protocol: UUID, suffix: str, proof: bytes) -> str: ...
    def confirm(self, protocol: UUID, suffix: str, proof: bytes) -> bool: ...


class Sellers:
    def __init__(
        self,
        central: str,
        transaction: Callable[[], AbstractContextManager[Applications]],
        mailbox: Mailbox | None = None,
    ) -> None:
        self.central = central
        self.mailbox = mailbox
        self.transaction = transaction

    def suffix(self, host: str) -> str:
        prefix, _, suffix = self.central.partition(".")
        if (
            host != self.central
            or prefix != "central"
            or not suffix
            or len(suffix) > 212
            or not all(
                re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
                for part in suffix.split(".")
            )
        ):
            raise UnknownStore
        return suffix

    def apply(self, host: str, operation: UUID, name: str, label: str, contact: str) -> Receipt:
        proposal = Proposal.prepare(name, label, self.suffix(host), contact)
        with self.transaction() as applications:
            protocol = applications.submit(operation, proposal)
        return Receipt(protocol, proposal.address)

    def request_code(self, host: str, protocol: UUID) -> None:
        suffix = self.suffix(host)
        if self.mailbox is None:
            raise DeliveryUnavailable
        code = secrets.token_hex(16)
        proof = hashlib.sha256(code.encode()).digest()
        with self.transaction() as applications:
            recipient = applications.issue(protocol, suffix, proof)
        # Never deliver an uncommitted code or hold the row lock while using SMTP.
        self.mailbox.send(recipient, protocol, code)

    def confirm_contact(self, host: str, protocol: UUID, code: str) -> None:
        suffix = self.suffix(host)
        if not re.fullmatch("[0-9a-fA-F]{32}", code):
            raise ConfirmationInvalid
        proof = hashlib.sha256(code.lower().encode()).digest()
        with self.transaction() as applications:
            accepted = applications.confirm(protocol, suffix, proof)
        # A failed attempt must commit before the rejection leaves the use case.
        if not accepted:
            raise ConfirmationInvalid
