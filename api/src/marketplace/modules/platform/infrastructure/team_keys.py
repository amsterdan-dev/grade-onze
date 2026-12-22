from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import text

from ..application.stores import AccessDenied, Session
from ..application.team_keys import Key, Member, Owner, TeamStore, Trial
from .postgres import Postgres, StoreRepository, digest


class TeamKeyJournal:
    def __init__(self, postgres: Postgres) -> None:
        self.postgres = postgres

    @contextmanager
    def transaction(self, host: str) -> Iterator[TeamStore]:
        with self.postgres.transaction(host) as repo:
            if not isinstance(repo, StoreRepository):
                raise TypeError("O cadastro de chaves exige o repositório da mesma transação.")
            repo.db.execute(text("SET LOCAL statement_timeout='5s'"))
            yield _TeamStore(repo, host)


class _TeamStore:
    def __init__(self, repo: StoreRepository, host: str) -> None:
        self.repo = repo
        self.host = host
        self.sid = ""
        self.principal: Owner | None = None
        self.pending: Trial | None = None
        self.members: list[Member] | None = None

    def session(self, token: str) -> Session:
        # Membership rotation takes the member lock before deleting the session.
        self.sid = digest(token)
        self.principal = None
        self.pending = None
        self.members = None
        row = self.repo.db.execute(
            text("SELECT * FROM team_key_owner(:host,:sid)"),
            {"host": self.host, "sid": self.sid},
        ).one_or_none()
        session = self.repo.session(token)
        if row is not None and row.actor == session.actor:
            key = (
                Key(row.credential, row.public_key, row.counter)
                if row.credential is not None
                else None
            )
            self.principal = Owner(row.actor, row.email, row.generation, key)
        return session

    def verify(self, email: str, password: str) -> UUID:
        return self.repo.verify(email, password)

    def owner(self, actor: UUID) -> Owner | None:
        return self.principal if self.principal and self.principal.actor == actor else None

    def _scope(self, owner: Owner, trial_id: UUID) -> dict[str, object]:
        if self.principal != owner:
            raise AccessDenied
        return {
            "host": self.host,
            "sid": self.sid,
            "actor": owner.actor,
            "generation": owner.generation,
            "trial": trial_id,
        }

    def issue(self, token: str, owner: Owner, trial: Trial) -> None:
        if self.sid != digest(token):
            raise AccessDenied
        issued = self.repo.db.scalar(
            text("""
                SELECT issue_team_key_trial(:host,:sid,:actor,:generation,
                    :trial,:nonce,:enroll)
            """),
            self._scope(owner, trial.id) | {"nonce": trial.challenge, "enroll": trial.register},
        )
        if issued is not True:
            raise AccessDenied

    def take(self, token: str, owner: Owner, trial_id: UUID) -> Trial | None:
        self.pending = None
        if self.sid != digest(token):
            return None
        row = self.repo.db.execute(
            text("SELECT * FROM take_team_key_trial(:host,:sid,:actor,:generation,:trial)"),
            self._scope(owner, trial_id),
        ).one_or_none()
        if row is not None:
            self.pending = Trial(trial_id, row.challenge, row.register)
        return self.pending

    def register(self, owner: Owner, key: Key) -> bool:
        if owner.key is not None or not self.pending or not self.pending.register:
            return False
        return self._finish(owner, key.credential, key.public_key, None, key.counter) is not None

    def advance(self, owner: Owner, counter: int) -> bool:
        self.members = None
        if owner.key is None or not self.pending or self.pending.register:
            return False
        self.members = self._finish(owner, owner.key.credential, None, owner.key.counter, counter)
        return self.members is not None

    def _finish(
        self,
        owner: Owner,
        credential: bytes,
        material: bytes | None,
        prior: int | None,
        counter: int,
    ) -> list[Member] | None:
        if self.pending is None:
            return None
        params = self._scope(owner, self.pending.id)
        self.pending = None
        params.update(credential=credential, material=material, prior=prior, counter=counter)
        data = self.repo.db.scalar(
            text("""
                SELECT finish_team_key_trial(:host,:sid,:actor,:generation,:trial,
                    :credential,:material,:prior,:counter)
            """),
            params,
        )
        if data is None:
            return None
        return [Member(item["email"], item["role"]) for item in data]

    def roster(self, owner: Owner) -> list[Member]:
        if self.principal != owner or self.members is None:
            raise AccessDenied
        return self.members
