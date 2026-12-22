"""CI-only public storefront fixture, using the same decisions as the local review."""

import os
from uuid import UUID

from review import local_desk

from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.owner_invites import Invitations
from marketplace.modules.platform.application.sellers import Sellers
from marketplace.modules.platform.domain.review import Verdict
from marketplace.modules.platform.infrastructure.mail import LocalInbox
from marketplace.modules.platform.infrastructure.owner_invites import OwnerInvites
from marketplace.modules.platform.infrastructure.sellers import SellerApplications


class Inbox:
    code: str

    def send(self, recipient: str, protocol: UUID, code: str) -> None:
        self.code = code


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
    print("Aurora Norte preparada com convite na caixa de teste.")


if __name__ == "__main__":
    main()
