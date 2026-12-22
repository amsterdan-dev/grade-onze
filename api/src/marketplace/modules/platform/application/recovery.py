import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from hashlib import sha256
from secrets import token_urlsafe
from typing import Protocol
from uuid import UUID

from ..domain.password import new_password
from .sellers import DeliveryUnavailable
from .stores import UnknownStore

logger = logging.getLogger(__name__)


class InvalidRecovery(Exception):
    pass


@dataclass(frozen=True, slots=True)
class RecoveryMail:
    delivery: UUID
    recipient: str = field(repr=False)


class RecoveryJournal(Protocol):
    def issue(self, address: str, recipient: str, proof: bytes) -> RecoveryMail | None: ...
    def revoke(self, address: str, delivery: UUID) -> None: ...
    def candidate(self, address: str, proof: bytes) -> bool: ...
    def consume(self, address: str, proof: bytes, encoded: str) -> str | None: ...


class RecoveryInbox(Protocol):
    def recover(self, recipient: str, address: str, code: str) -> None: ...
    def changed(self, recipient: str, address: str) -> None: ...


class Recoveries:
    def __init__(
        self, journal: RecoveryJournal, inbox: RecoveryInbox | None, encode: Callable[[str], str]
    ) -> None:
        self.journal = journal
        self.inbox = inbox
        self.encode = encode

    def require_enabled(self) -> RecoveryInbox:
        if self.inbox is None:
            raise UnknownStore
        return self.inbox

    def request(self, host: str, email: str) -> None:
        inbox = self.require_enabled()
        code = token_urlsafe(32)
        letter = self.journal.issue(host, email.strip().casefold(), sha256(code.encode()).digest())
        if letter is None:
            return
        try:
            inbox.recover(letter.recipient, host, code)
        except DeliveryUnavailable:
            self.journal.revoke(host, letter.delivery)
            logger.warning("Falha no envio da recuperação. Emissão invalidada.")

    def reset(self, host: str, code: str, password: str) -> None:
        inbox = self.require_enabled()
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", code):
            raise InvalidRecovery
        value = new_password(password, host, code)
        proof = sha256(code.encode()).digest()
        if not self.journal.candidate(host, proof):
            raise InvalidRecovery
        recipient = self.journal.consume(host, proof, self.encode(value))
        if recipient is None:
            raise InvalidRecovery
        try:
            inbox.changed(recipient, host)
        except DeliveryUnavailable:
            # The transaction revoking all sessions has already committed.
            logger.warning("Aviso de troca de senha indisponível.")
