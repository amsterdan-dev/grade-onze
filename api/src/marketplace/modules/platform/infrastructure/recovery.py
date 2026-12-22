from uuid import UUID

from sqlalchemy import text

from ..application.recovery import RecoveryMail
from .credential_store import CredentialStore


class RecoveryJournal(CredentialStore):
    def issue(self, address: str, recipient: str, proof: bytes) -> RecoveryMail | None:
        with self._store(address) as db:
            row = db.execute(
                text("SELECT * FROM issue_recovery(:host,:email,:proof)"),
                {"host": address, "email": recipient, "proof": proof},
            ).one_or_none()
            if row is None:
                return None
            return RecoveryMail(row.delivery, row.recipient)

    def revoke(self, address: str, delivery: UUID) -> None:
        with self._store(address) as db:
            db.execute(text("SELECT fail_recovery(:delivery)"), {"delivery": delivery})

    def candidate(self, address: str, proof: bytes) -> bool:
        with self._store(address) as db:
            return (
                db.scalar(
                    text("SELECT recovery_candidate(:host,:proof)"),
                    {"host": address, "proof": proof},
                )
                is True
            )

    def consume(self, address: str, proof: bytes, encoded: str) -> str | None:
        with self._store(address) as db:
            recipient: str | None = db.scalar(
                text("SELECT consume_recovery(:host,:proof,:encoded)"),
                {"host": address, "proof": proof, "encoded": encoded},
            )
            return recipient
