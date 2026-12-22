import re
from collections.abc import Callable
from hashlib import sha256
from typing import Protocol

from ..domain.password import new_password


class InvalidInvite(Exception):
    pass


class PendingOwners(Protocol):
    def candidate(self, host: str, proof: bytes) -> bool: ...
    def activate(self, host: str, proof: bytes, encoded: str) -> bool: ...


class Enrollment:
    def __init__(self, owners: PendingOwners, encode: Callable[[str], str]) -> None:
        self.owners = owners
        self.encode = encode

    def accept(self, host: str, code: str, password: str) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", code):
            raise InvalidInvite
        value = new_password(password, host, code)
        proof = sha256(code.encode()).digest()
        if not self.owners.candidate(host, proof):
            raise InvalidInvite
        # Keep Argon2 outside the transaction and recheck eligibility under lock.
        encoded = self.encode(value)
        if not self.owners.activate(host, proof, encoded):
            raise InvalidInvite
