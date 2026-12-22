from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import text

from ..application.stores import AccessDenied, Session, UnknownStore
from ..application.team_keys import Key, Member, Owner, TeamStore, Trial
from ..domain.team_access import Access, Change, Preview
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

    @contextmanager
    def write(self, host: str) -> Iterator[TeamStore]:
        # Only the final confirmation needs the exclusive host lock. Acquiring it
        # before any shared lock avoids upgrades against concurrent confirmations.
        with self.postgres.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout='5s'"))
            shop = db.scalar(text("SELECT lock_panel_host(:host)"), {"host": host})
            if shop is None:
                raise UnknownStore
            db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(shop)})
            yield _TeamStore(StoreRepository(self.postgres, db, shop), host, writable=True)


class _TeamStore:
    def __init__(self, repo: StoreRepository, host: str, *, writable: bool = False) -> None:
        self.repo = repo
        self.host = host
        self.writable = writable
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
        self._issue(token, owner, trial, None, None)

    def preview(self, owner: Owner, ticket: UUID) -> Preview | None:
        if self.principal != owner or owner.key is None:
            return None
        row = self.repo.db.execute(
            text("SELECT * FROM panel_preview(:host,:sid,:ticket)"),
            {"host": self.host, "sid": self.sid, "ticket": ticket},
        ).one_or_none()
        if row is None:
            return None
        return Preview(
            row.protocol,
            self.host,
            row.owner_id,
            row.owner_revision,
            row.generation,
            row.member_id,
            row.member_revision,
            row.recipient,
            Access(row.prior),
        )

    def issue_change(
        self, token: str, owner: Owner, trial: Trial, ticket: UUID, change: Change
    ) -> None:
        if trial.register or self.preview(owner, ticket) != change.before:
            raise AccessDenied
        self._issue(token, owner, trial, ticket, change)

    def _issue(
        self, token: str, owner: Owner, trial: Trial, ticket: UUID | None, change: Change | None
    ) -> None:
        if self.sid != digest(token):
            raise AccessDenied
        params = self._scope(owner, trial.id)
        params.update(
            nonce=trial.challenge,
            enroll=trial.register,
            ticket=ticket,
            desired=change.after.value if change else None,
            code=change.reference if change else None,
        )
        issued = self.repo.db.scalar(
            text("""
                SELECT issue_panel_trial(:host,:sid,:actor,:generation,
                    :trial,:nonce,:enroll,:ticket,:desired,:code)
            """),
            params,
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
                SELECT finish_panel_roster(:host,:sid,:actor,:generation,:trial,
                    :credential,:material,:prior,:counter)
            """),
            params,
        )
        if data is None:
            return None
        return [Member(item["email"], item["role"], UUID(item["preview"])) for item in data]

    def roster(self, owner: Owner) -> list[Member]:
        if self.principal != owner or self.members is None:
            raise AccessDenied
        return self.members

    def apply(self, owner: Owner, counter: int, ticket: UUID, after: Access) -> str | None:
        if not self.writable or owner.key is None or not self.pending or self.pending.register:
            return None
        params = self._scope(owner, self.pending.id)
        self.pending = None
        params.update(
            credential=owner.key.credential,
            prior=owner.key.counter,
            counter=counter,
            ticket=ticket,
            desired=after.value,
        )
        reference: str | None = self.repo.db.scalar(
            text("""
                SELECT finish_panel_change(:host,:sid,:actor,:generation,:trial,
                    :credential,:prior,:counter,:ticket,:desired)
            """),
            params,
        )
        return reference
