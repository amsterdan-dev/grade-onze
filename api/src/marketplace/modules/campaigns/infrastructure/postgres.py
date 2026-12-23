import json
from datetime import datetime
from uuid import UUID

from sqlalchemy import Connection, text

from ..application.ports import Document
from ..domain.window import Phase


class CampaignJournal:
    def __init__(self, db: Connection, shop: UUID, campaign: UUID) -> None:
        self.db = db
        self.scope = {"shop": shop, "campaign": campaign}

    def directory(self) -> Document:
        return dict(
            self.db.execute(text("SELECT campaign_directory(:shop)"), self.scope).scalar_one()
        )

    def prior(self, key: UUID, digest: str) -> UUID | None:
        result: UUID | None = self.db.scalar(
            text("SELECT campaign_prior(:shop,:key,:digest)"),
            self.scope | {"key": key, "digest": digest},
        )

        return result

    def record(self, key: UUID, digest: str, verb: str) -> None:
        self.db.execute(
            text("SELECT campaign_record(:shop,:campaign,:key,:digest,:verb)"),
            self.scope | {"key": key, "digest": digest, "verb": verb},
        )

    def detail(self, mode: str = "read") -> Document:
        # Revision 0024 introduced the shared lock for concurrent shirt choices.
        if mode == "shared":
            mode = "uniform"
        return dict(
            self.db.execute(
                text("SELECT campaign_detail(:shop,:campaign,:mode)"), self.scope | {"mode": mode}
            ).scalar_one()
        )

    def propose(self, revision: int, offer: Document) -> None:
        rules = {
            key: offer[key] for key in ("model", "exclusive", "minimum", "profile", "prices", "art")
        }
        rules.update(
            name=offer["team"],
            art_policy=offer.get("art_policy", "joint"),
            policy="joint_refund",
            payment="individual",
            amendments="publisher_before_acceptance",
        )
        self.db.execute(
            text("""
            SELECT campaign_offer(:shop,:campaign,:revision,:address,:deadline,
                                  CAST(:rules AS jsonb))
        """),
            self.scope
            | {
                "revision": revision,
                "address": offer["captain_email"],
                "deadline": datetime.fromisoformat(offer["closes_at"]),
                "rules": json.dumps(rules),
            },
        )

    def enroll(self, verb: str, body: Document) -> None:
        self.db.execute(
            text("""
            SELECT campaign_enroll(:shop,:campaign,:verb,:revision,:address,CAST(:invite AS uuid))
        """),
            self.scope
            | {
                "verb": verb,
                "revision": body.get("revision"),
                "address": body.get("email"),
                "invite": body.get("invitation_id"),
            },
        )

    def choose(self, member: UUID, revision: int, choice: Document) -> None:
        self.db.execute(
            text("""
            SELECT campaign_choice(:shop,:campaign,:member,:revision,CAST(:choice AS jsonb))
        """),
            self.scope | {"member": member, "revision": revision, "choice": json.dumps(choice)},
        )

    def advance(self, phase: Phase | None, changed: bool = False) -> None:
        self.db.execute(
            text("SELECT campaign_advance(:shop,:campaign,:phase,:changed)"),
            self.scope | {"phase": phase, "changed": changed},
        )
