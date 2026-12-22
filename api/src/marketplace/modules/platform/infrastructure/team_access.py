from uuid import UUID

from sqlalchemy import Engine, text

from ..application.team_access import AccessConflict, Unavailable
from ..application.team_invites import TeamTarget
from ..domain.team_access import Access, Change, Preview


class TeamAccessJournal:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def inspect(self, protocol: UUID, address: str, principal: str, recipient: str) -> Preview:
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout='5s'"))
            row = db.execute(
                text("SELECT * FROM inspect_team(:protocol,:host,:owner,:recipient)"),
                {"protocol": protocol, "host": address, "owner": principal, "recipient": recipient},
            ).one_or_none()
            if row is None:
                raise Unavailable
            return Preview(
                protocol,
                address,
                row.owner_id,
                row.owner_revision,
                row.generation,
                row.member_id,
                row.member_revision,
                recipient,
                Access.EDITOR if row.can_edit else Access.READER,
            )

    def receipt(self, target: TeamTarget, reference: str) -> Access | None:
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout='5s'"))
            value = db.scalar(
                text("SELECT team_receipt(:protocol,:host,:reference,:recipient)"),
                {
                    "protocol": target.protocol,
                    "host": target.host,
                    "reference": reference,
                    "recipient": target.email,
                },
            )
            return Access(value) if value is not None else None

    def save(self, decision: Change) -> None:
        before = decision.before
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout='5s'"))
            saved = db.scalar(
                text("""
                SELECT apply_team_change(:protocol,:host,:owner,:owner_revision,:generation,
                        :member,:member_revision,:recipient,:after,:reference)
            """),
                {
                    "protocol": before.protocol,
                    "host": before.host,
                    "owner": before.owner,
                    "owner_revision": before.owner_revision,
                    "generation": before.generation,
                    "member": before.member,
                    "member_revision": before.member_revision,
                    "recipient": before.recipient,
                    "after": decision.after.value,
                    "reference": decision.reference,
                },
            )
            if saved is not True:
                raise AccessConflict
