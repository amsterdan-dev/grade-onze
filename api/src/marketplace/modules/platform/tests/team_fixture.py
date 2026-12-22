from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import Engine

from marketplace.bootstrap.api import app, engine
from marketplace.modules.platform.application.review import Reviews
from marketplace.modules.platform.application.sellers import Sellers
from marketplace.modules.platform.application.team_invites import TeamTarget
from marketplace.modules.platform.infrastructure.owner_invites import OwnerInvites
from marketplace.modules.platform.infrastructure.review import ReviewTransactions
from marketplace.modules.platform.infrastructure.sellers import SellerApplications
from marketplace.modules.platform.infrastructure.team_invites import TeamInvites


class Mail:
    code: str

    def send(self, address: str, protocol: UUID, code: str) -> None:
        self.code = code


def prepare_team(
    reviewer: Engine,
    host: str,
    principal: str,
    recipient: str,
    owner_password: str,
    member_password: str,
    reference: str,
    extra_member: str | None = None,
) -> UUID:
    slug = host.split(".")[0]
    origin = "https://" + host
    central = "central.localhost"
    inbox = Mail()
    sellers = Sellers(central, SellerApplications(engine).transaction, inbox)
    protocol = sellers.apply(central, uuid4(), slug.title(), slug, principal).protocol
    sellers.request_code(central, protocol)
    sellers.confirm_contact(central, protocol, inbox.code)
    reviews = Reviews(ReviewTransactions(reviewer).transaction, frozenset([host]))
    reviews.submit(reviews.inspect(protocol), host, reference, "aprovar")
    with TestClient(app, base_url=origin) as client:
        invites = [("owner", principal, owner_password), ("team", recipient, member_password)]
        if extra_member:
            invites.append(("team", extra_member, member_password))
        for role, email, password in invites:
            code = token_urlsafe(32)
            proof = sha256(code.encode()).digest()
            if role == "owner":
                OwnerInvites(reviewer).issue(protocol, host, proof)
            else:
                TeamInvites(reviewer).issue(TeamTarget(protocol, host, email), proof)
            response = client.post(
                f"/api/{role}-enrollments",
                headers={"Origin": origin},
                json={"code": code, "password": password},
            )
            assert response.status_code == 204
    return protocol
