from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID, uuid4

import pytest

from marketplace.modules.platform.application.recovery import (
    InvalidRecovery,
    Recoveries,
    RecoveryMail,
)
from marketplace.modules.platform.application.sellers import DeliveryUnavailable
from marketplace.modules.platform.application.stores import UnknownStore
from marketplace.modules.platform.domain.password import WeakPassword

host = "aurora.localhost"
contact = "equipe@example.test"


class Journal:
    issued: bytes | None = None
    delivery = uuid4()
    failed: UUID | None = None
    accepted = False
    lost = False

    def issue(self, address: str, recipient: str, proof: bytes) -> RecoveryMail | None:
        assert address == host
        if recipient != contact:
            return None
        self.issued = proof
        return RecoveryMail(self.delivery, recipient)

    def revoke(self, address: str, delivery: UUID) -> None:
        assert address == host
        self.failed = delivery

    def candidate(self, address: str, proof: bytes) -> bool:
        return address == host and proof == self.issued

    def consume(self, address: str, proof: bytes, encoded: str) -> str | None:
        if self.lost or not self.candidate(address, proof):
            return None
        assert encoded == "encoded"
        self.accepted = True
        self.issued = None
        return contact


class Inbox:
    code: str | None = None
    notified = False
    offline = False

    def recover(self, recipient: str, address: str, code: str) -> None:
        assert recipient == contact
        assert address == host
        if self.offline:
            raise DeliveryUnavailable
        self.code = code

    def changed(self, recipient: str, address: str) -> None:
        assert recipient == contact
        assert address == host
        if self.offline:
            raise DeliveryUnavailable
        self.notified = True


def test_reset_uses_one_random_code_and_sends_a_separate_notice() -> None:
    repo, inbox = Journal(), Inbox()
    service = Recoveries(repo, inbox, lambda _: "encoded")
    service.request(host, "  EQUIPE@example.test ")
    assert inbox.code is not None
    assert len(inbox.code) == 43
    assert repo.issued == sha256(inbox.code.encode()).digest()
    assert contact not in repr(RecoveryMail(repo.delivery, contact))
    with pytest.raises(WeakPassword):
        service.reset(host, inbox.code, "123456789012345")
    service.reset(host, inbox.code, token_urlsafe(24))
    assert repo.accepted
    assert inbox.notified
    with pytest.raises(InvalidRecovery):
        service.reset(host, inbox.code, token_urlsafe(24))


def test_no_hash_or_message_for_unknown_account_or_wrong_proof() -> None:
    def forbidden(value: str) -> str:
        raise AssertionError

    repo, inbox = Journal(), Inbox()
    service = Recoveries(repo, inbox, forbidden)
    service.request(host, "ausente@example.test")
    assert inbox.code is None
    for code in ("bad", token_urlsafe(32)):
        with pytest.raises(InvalidRecovery):
            service.reset(host, code, token_urlsafe(24))
    with pytest.raises(UnknownStore):
        Recoveries(repo, None, forbidden).request(host, contact)
    with pytest.raises(UnknownStore):
        Recoveries(repo, None, forbidden).reset(host, token_urlsafe(32), token_urlsafe(24))


def test_revocation_during_hash_blocks_the_change() -> None:
    repo, inbox = Journal(), Inbox()

    def encode(value: str) -> str:
        repo.lost = True
        return "encoded"

    service = Recoveries(repo, inbox, encode)
    service.request(host, contact)
    assert inbox.code
    with pytest.raises(InvalidRecovery):
        service.reset(host, inbox.code, token_urlsafe(24))
    assert not repo.accepted
    assert not inbox.notified


def test_delivery_failure_revokes_only_its_generation_and_notice_cannot_undo_reset() -> None:
    repo, inbox = Journal(), Inbox()
    service = Recoveries(repo, inbox, lambda _: "encoded")
    inbox.offline = True
    service.request(host, contact)
    assert repo.failed == repo.delivery
    inbox.offline = False
    service.request(host, contact)
    assert inbox.code
    inbox.offline = True
    service.reset(host, inbox.code, token_urlsafe(24))
    assert repo.accepted
