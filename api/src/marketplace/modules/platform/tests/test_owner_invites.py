from hashlib import sha256
from uuid import UUID, uuid4

import pytest

from marketplace.modules.platform.application.owner_invites import (
    Dispatch,
    Invitations,
    InviteUnavailable,
)
from marketplace.modules.platform.application.sellers import DeliveryUnavailable
from marketplace.modules.platform.infrastructure.mail import LocalInbox

host = "uniao-vale.localhost"


class Journal:
    digest: bytes | None = None
    cancelled: UUID | None = None

    def __init__(self) -> None:
        self.protocol = uuid4()
        self.dispatch = Dispatch(uuid4(), "titular@example.test")

    def issue(self, protocol: UUID, address: str, proof: bytes) -> Dispatch:
        assert protocol == self.protocol
        assert address == host
        self.digest = proof
        return self.dispatch

    def revoke(self, protocol: UUID, address: str, delivery: UUID | None) -> bool:
        assert protocol == self.protocol
        assert address == host
        self.cancelled = delivery
        return True


class Inbox:
    def __init__(self, journal: Journal, *, offline: bool = False) -> None:
        self.journal = journal
        self.offline = offline
        self.sent = 0

    def invite(self, recipient: str, address: str, code: str) -> None:
        assert address == host
        assert recipient == self.journal.dispatch.recipient
        assert len(code) >= 40
        assert sha256(code.encode()).digest() == self.journal.digest
        if self.offline:
            raise DeliveryUnavailable
        self.sent += 1


def test_only_the_pending_owner_receives_the_code_and_new_issues_rotate_it() -> None:
    journal = Journal()
    mailbox = Inbox(journal)
    invites = Invitations(journal, mailbox, frozenset([host]))
    invites.send(journal.protocol, host)
    first = journal.digest
    invites.send(journal.protocol, host)
    assert mailbox.sent == 2
    assert first is not None
    assert journal.digest != first
    assert journal.dispatch.recipient not in repr(journal.dispatch)


def test_failed_delivery_revokes_only_its_own_generation() -> None:
    journal = Journal()
    invites = Invitations(journal, Inbox(journal, offline=True), frozenset([host]))
    with pytest.raises(DeliveryUnavailable):
        invites.send(journal.protocol, host)
    assert journal.cancelled == journal.dispatch.identifier


def test_unknown_host_and_real_mailbox_are_rejected_before_smtp() -> None:
    journal = Journal()
    invites = Invitations(journal, Inbox(journal), frozenset([host]))
    with pytest.raises(InviteUnavailable):
        invites.send(journal.protocol, "outra.localhost")
    assert journal.digest is None
    with pytest.raises(DeliveryUnavailable):
        LocalInbox().invite("teste@example.org", host, "invalid")
