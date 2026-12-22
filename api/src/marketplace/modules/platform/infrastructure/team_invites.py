from uuid import UUID

from sqlalchemy import Engine, text

from ..application.owner_invites import InviteLimited, InviteUnavailable
from ..application.team_invites import TeamTarget


class TeamInvites:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def issue(self, to: TeamTarget, proof: bytes) -> UUID:
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout = '5s'"))
            row = db.execute(
                text("SELECT * FROM issue_team_invite(:protocol,:host,:email,:proof)"),
                {"protocol": to.protocol, "host": to.host, "email": to.email, "proof": proof},
            ).one_or_none()
            if row is None:
                raise InviteUnavailable
            if row.outcome == "limited":
                raise InviteLimited
            if row.outcome != "issued" or not isinstance(row.delivery, UUID):
                raise RuntimeError("Resultado de convite desconhecido")
            return row.delivery

    def revoke(self, to: TeamTarget, delivery: UUID | None) -> bool:
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout = '5s'"))
            return (
                db.scalar(
                    text("SELECT revoke_team_invite(:protocol,:host,:email,:delivery)"),
                    {
                        "protocol": to.protocol,
                        "host": to.host,
                        "email": to.email,
                        "delivery": delivery,
                    },
                )
                is True
            )
