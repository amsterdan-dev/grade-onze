import re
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


class Applications(Protocol):
    def submit(self, operation: UUID, proposal: Proposal) -> UUID: ...


class Sellers:
    def __init__(
        self, central: str, transaction: Callable[[], AbstractContextManager[Applications]]
    ) -> None:
        self.central = central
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
