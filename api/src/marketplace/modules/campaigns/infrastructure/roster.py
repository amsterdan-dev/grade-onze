"""Campaign assignments use the same transaction as the member's choices."""

from uuid import UUID

from sqlalchemy import Connection, text

from ..domain.roster import NumberTaken, normalize_number


class Roster:
    def __init__(self, db: Connection, store: UUID, campaign: UUID) -> None:
        self.db = db
        self.scope = {"shop": store, "campaign": campaign}

    def assign(self, member: UUID, number: int) -> None:
        accepted = self.db.scalar(
            text("SELECT roster_assign(:shop,:campaign,:member,:number)"),
            {**self.scope, "member": member, "number": normalize_number(number)},
        )
        if accepted is False:
            raise NumberTaken

    def release(self, member: UUID) -> None:
        self.db.execute(
            text("SELECT roster_release(:shop,:campaign,:member)"),
            {**self.scope, "member": member},
        )

    def numbers(self) -> dict[UUID, int]:
        rows = self.db.execute(
            text("SELECT member_id,number FROM roster_numbers(:shop,:campaign)"), self.scope
        )
        return {row.member_id: row.number for row in rows}
