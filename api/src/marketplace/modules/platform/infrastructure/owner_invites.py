from uuid import UUID

from sqlalchemy import Engine, text

from ..application.owner_invites import Dispatch, InviteLimited, InviteUnavailable


class OwnerInvites:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def issue(self, protocol: UUID, address: str, proof: bytes) -> Dispatch:
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout = '5s'"))
            row = db.execute(
                text("SELECT * FROM issue_owner_invite(:protocol,:host,:proof)"),
                {"protocol": protocol, "host": address, "proof": proof},
            ).one_or_none()
            if row is None:
                raise InviteUnavailable
            if row.outcome == "limited":
                raise InviteLimited
            if row.outcome != "issued" or not isinstance(row.delivery, UUID) or not row.recipient:
                raise RuntimeError("Resultado de convite desconhecido")
            return Dispatch(row.delivery, row.recipient)

    def revoke(self, protocol: UUID, address: str, delivery: UUID | None) -> bool:
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout = '5s'"))
            return (
                db.scalar(
                    text("SELECT revoke_owner_invite(:protocol,:host,:delivery)"),
                    {"protocol": protocol, "host": address, "delivery": delivery},
                )
                is True
            )
