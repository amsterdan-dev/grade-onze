from hashlib import sha256
from uuid import UUID, uuid4

import pytest

from marketplace.modules.platform.application.owner_invites import InviteUnavailable
from marketplace.modules.platform.application.sellers import DeliveryUnavailable
from marketplace.modules.platform.application.team_invites import TeamInvitations, TeamTarget

host = "uniao-vale.localhost"
target = TeamTarget(uuid4(), host, "nova@example.test")


class Desk:
    delivery = uuid4()
    fingerprint: bytes | None = None
    revoked: UUID | None = None

    def issue(self, to: TeamTarget, proof: bytes) -> UUID:
        assert to == target
        self.fingerprint = proof
        return self.delivery

    def revoke(self, to: TeamTarget, delivery: UUID | None) -> bool:
        assert to == target
        self.revoked = delivery
        return True

    def invite_team(self, recipient: str, address: str, code: str) -> None:
        assert recipient == target.email
        assert address == host
        assert len(code) == 43
        assert sha256(code.encode()).digest() == self.fingerprint
        raise DeliveryUnavailable


def test_team_recipient_is_normalized_and_private() -> None:
    assert TeamTarget(target.protocol, host, " Nova@Example.Test ") == target
    assert target.email not in repr(target)
    for value in (
        "p@example.org",
        "two@example.test,x@example.test",
        "bad\n@example.test",
        "@example.test",
    ):
        with pytest.raises(InviteUnavailable):
            TeamTarget(target.protocol, host, value)


def test_team_dispatch_compensates_only_the_failed_generation() -> None:
    desk = Desk()
    sender = TeamInvitations(desk, desk, frozenset([host]))
    with pytest.raises(DeliveryUnavailable):
        sender.send(target)
    assert desk.revoked == desk.delivery
    assert sender.revoke(target)
    assert desk.revoked is None


def test_unknown_host_can_still_close_an_invitation() -> None:
    desk = Desk()
    sender = TeamInvitations(desk, desk, frozenset())
    with pytest.raises(InviteUnavailable):
        sender.send(target)
    assert desk.fingerprint is None
    assert sender.revoke(target)
