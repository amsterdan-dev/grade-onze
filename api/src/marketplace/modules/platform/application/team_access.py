from typing import Protocol
from uuid import UUID

from ..domain.team_access import Access, Action, Change, Preview, confirm
from .team_invites import TeamTarget


class Unavailable(Exception):
    pass


class AccessConflict(Exception):
    pass


class AccessJournal(Protocol):
    def inspect(self, protocol: UUID, address: str, principal: str, recipient: str) -> Preview: ...
    def receipt(self, target: TeamTarget, reference: str) -> Access | None: ...
    def save(self, decision: Change) -> None: ...


class TeamAccess:
    def __init__(self, journal: AccessJournal, hosts: frozenset[str]) -> None:
        self.journal = journal
        self.hosts = hosts

    def inspect(self, protocol: UUID, address: str, principal: str, recipient: str) -> Preview:
        if address not in self.hosts:
            raise Unavailable
        owner = TeamTarget(protocol, address, principal)
        member = TeamTarget(protocol, address, recipient)
        if owner == member:
            raise Unavailable
        return self.journal.inspect(protocol, address, owner.email, member.email)

    def receipt(
        self, protocol: UUID, address: str, recipient: str, reference: str
    ) -> Access | None:
        if address not in self.hosts:
            raise Unavailable
        return self.journal.receipt(TeamTarget(protocol, address, recipient), reference)

    def apply(self, preview: Preview, action: Action, reference: str, phrase: str) -> None:
        if preview.host not in self.hosts:
            raise Unavailable
        decision = confirm(preview, action, reference, phrase)
        self.journal.save(decision)
