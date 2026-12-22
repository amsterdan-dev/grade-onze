from sqlalchemy import text

from .credential_store import CredentialStore


class PendingInvitations(CredentialStore):
    candidate_query: str
    activation_query: str

    def candidate(self, host: str, proof: bytes) -> bool:
        with self._store(host) as db:
            return (
                db.scalar(
                    text(self.candidate_query),
                    {"host": host, "proof": proof},
                )
                is True
            )

    def activate(self, host: str, proof: bytes, encoded: str) -> bool:
        with self._store(host) as db:
            return (
                db.scalar(
                    text(self.activation_query),
                    {"host": host, "proof": proof, "encoded": encoded},
                )
                is True
            )


class PendingOwners(PendingInvitations):
    candidate_query = "SELECT owner_candidate(:host,:proof)"
    activation_query = "SELECT enroll_owner(:host,:proof,:encoded)"


class PendingTeam(PendingInvitations):
    candidate_query = "SELECT team_candidate(:host,:proof)"
    activation_query = "SELECT enroll_team(:host,:proof,:encoded)"
