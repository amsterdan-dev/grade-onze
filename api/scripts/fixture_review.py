"""CI-only public storefront fixture, using the same decisions as the local review."""

import os
from uuid import UUID

from argon2 import PasswordHasher
from review import local_desk

from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.enrollment import Enrollment
from marketplace.modules.platform.application.owner_invites import Invitations
from marketplace.modules.platform.application.sellers import Receipt, Sellers
from marketplace.modules.platform.application.team_invites import TeamInvitations, TeamTarget
from marketplace.modules.platform.domain.review import Verdict
from marketplace.modules.platform.infrastructure.enrollment import PendingOwners, PendingTeam
from marketplace.modules.platform.infrastructure.mail import LocalInbox
from marketplace.modules.platform.infrastructure.owner_invites import OwnerInvites
from marketplace.modules.platform.infrastructure.sellers import SellerApplications
from marketplace.modules.platform.infrastructure.team_invites import TeamInvites


class Inbox:
    code: str

    def send(self, recipient: str, protocol: UUID, code: str) -> None:
        self.code = code


class CapturedInvite:
    code: str

    def invite(self, recipient: str, address: str, code: str) -> None:
        self.code = code

    invite_team = invite


def prepare_team(
    sellers: Sellers,
    inbox: Inbox,
    operator: OwnerInvites,
    application: Receipt,
    evidence: str,
    recipient: str,
    pending: str | None = None,
) -> None:
    central = "central.localhost"
    address = application.address
    approved = frozenset([address])
    protocol = application.protocol
    sellers.request_code(central, protocol)
    sellers.confirm_contact(central, protocol, inbox.code)
    desk = local_desk()
    result = desk.submit(desk.inspect(protocol), address, evidence, "aprovar")
    assert result.verdict == Verdict.APPROVE
    invite = CapturedInvite()
    Invitations(operator, invite, approved).send(protocol, address)
    owners = PendingOwners(database("grade_app", "DB_PASSWORD"))
    Enrollment(owners, PasswordHasher().hash).accept(
        address, invite.code, os.environ["DEMO_PASSWORD"]
    )
    register = TeamInvites(database("grade_review", "REVIEW_PASSWORD"))
    if pending:
        team = TeamInvitations(register, LocalInbox(), approved)
        team.send(TeamTarget(protocol, address, pending))
    receiver = CapturedInvite()
    TeamInvitations(register, receiver, approved).send(TeamTarget(protocol, address, recipient))
    members = PendingTeam(database("grade_app", "DB_PASSWORD"))
    Enrollment(members, PasswordHasher().hash).accept(
        address, receiver.code, os.environ["DEMO_PASSWORD"]
    )


def main() -> None:
    if os.getenv("ENVIRONMENT") != "test":
        raise SystemExit("Somente no banco descartável da CI.")
    host = "central.localhost"
    inbox = Inbox()
    repo = SellerApplications(database("grade_app", "DB_PASSWORD"))
    sellers = Sellers(host, repo.transaction, inbox)
    application = sellers.apply(host, UUID(int=812), "Aurora", "aurora-norte", "norte@example.test")
    sellers.request_code(host, application.protocol)
    sellers.confirm_contact(host, application.protocol, inbox.code)
    desk = local_desk()
    dossier = desk.inspect(application.protocol)
    result = desk.submit(dossier, "aurora-norte.localhost", "FIC-301200", "aprovar")
    assert result.verdict == Verdict.APPROVE
    operator = OwnerInvites(database("grade_review", "REVIEW_PASSWORD"))
    invitations = Invitations(operator, LocalInbox(), frozenset([dossier.address]))
    invitations.send(dossier.protocol, dossier.address)
    vale = sellers.apply(host, UUID(int=813), "União do Vale", "uniao-vale", "vale@example.test")
    prepare_team(
        sellers,
        inbox,
        operator,
        vale,
        "FIC-301201",
        "rede@example.test",
        pending="banco@example.test",
    )
    campeiras = sellers.apply(
        host, UUID(int=814), "Campeiras", "campeiras", "campeiras@example.test"
    )
    prepare_team(sellers, inbox, operator, campeiras, "FIC-301202", "ala@example.test")
    print("Convites da titular e da equipe na caixa de teste.")


if __name__ == "__main__":
    main()
