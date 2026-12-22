from hashlib import sha256
from secrets import token_urlsafe

import pytest

from marketplace.modules.platform.application.enrollment import Enrollment, InvalidInvite
from marketplace.modules.platform.domain.password import WeakPassword, new_password


def test_password_is_checked_as_a_whole_and_normalized_without_trimming() -> None:
    code = token_urlsafe(32)
    for weak in ("uma frase", "x" * 15, "a" * 129, "123456789012345", code, "  " * 10):
        with pytest.raises(WeakPassword):
            new_password(weak, "aurora.localhost", code)
    phrase = "  Camisa da selec\u0327a\u0303o " + token_urlsafe(8)
    assert new_password(phrase, "aurora.localhost", code).startswith("  Camisa da seleção ")


class Pending:
    def __init__(self, code: str) -> None:
        self.fingerprint = sha256(code.encode()).digest()
        self.attempts = 0

    def candidate(self, host: str, proof: bytes) -> bool:
        return host == "aurora.localhost" and proof == self.fingerprint

    def activate(self, host: str, proof: bytes, encoded: str) -> bool:
        self.attempts += 1
        assert self.candidate(host, proof)
        assert encoded == "encoded"
        # The operator revoked the invitation while the password was being hashed.
        return False


def test_invalid_codes_do_not_hash_and_a_revocation_during_hashing_wins() -> None:
    code = token_urlsafe(32)
    book = Pending(code)
    calls = 0

    def encode(value: str) -> str:
        nonlocal calls
        calls += 1
        return "encoded"

    service = Enrollment(book, encode)
    password = token_urlsafe(24)
    for invalid in (code[:-1], "!" * 43, token_urlsafe(32)):
        with pytest.raises(InvalidInvite):
            service.accept("aurora.localhost", invalid, password)
    assert calls == 0
    with pytest.raises(InvalidInvite):
        service.accept("aurora.localhost", code, password)
    assert calls == 1
    assert book.attempts == 1
