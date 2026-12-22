import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import Connection, Engine, text

from ..application.moderation import Desk
from ..application.stores import AccessDenied, LoginRequired
from ..application.team_keys import Key, Owner, Trial
from ..domain.moderation import Suspension, Target
from .postgres import digest


class ModerationJournal:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.hasher = PasswordHasher()
        self.fallback = self.hasher.hash(secrets.token_urlsafe(32))

    @contextmanager
    def transaction(self) -> Iterator[Desk]:
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout='5s'"))
            yield _Desk(db, self)


def _scope(token: str, owner: Owner, trial_id: UUID) -> dict[str, object]:
    return {
        "sid": digest(token),
        "actor": owner.actor,
        "generation": owner.generation,
        "trial": trial_id,
    }


def _decision(intent: Suspension | None) -> dict[str, object]:
    return {
        "store": intent.target.id if intent else None,
        "host": intent.target.host if intent else None,
        "name": intent.target.name if intent else None,
        "revision": intent.target.revision if intent else None,
        "reason": intent.reason.value if intent else None,
    }


class _Desk:
    def __init__(self, db: Connection, journal: ModerationJournal) -> None:
        self.db = db
        self.journal = journal
        self.pending: Trial | None = None

    def verify(self, email: str, password: str) -> UUID:
        row = self.db.execute(
            text("SELECT * FROM moderation_candidate(:email)"), {"email": email}
        ).one_or_none()
        encoded = row.password_hash if row else self.journal.fallback
        try:
            self.journal.hasher.verify(encoded, password)
        except VerifyMismatchError as error:
            raise LoginRequired from error
        if row is None:
            raise LoginRequired
        actor: UUID = row.actor
        return actor

    def start(self, actor: UUID, token: str, csrf: str) -> None:
        if not self.db.scalar(
            text("SELECT start_moderation(:actor,:sid,:csrf)"),
            {"actor": actor, "sid": digest(token), "csrf": csrf},
        ):
            raise LoginRequired

    def end(self, token: str) -> None:
        self.db.execute(text("SELECT end_moderation(:sid)"), {"sid": digest(token)})

    def operator(self, token: str) -> tuple[Owner, str]:
        if not token:
            raise LoginRequired
        row = self.db.execute(
            text("SELECT * FROM moderation_operator(:sid)"), {"sid": digest(token)}
        ).one_or_none()
        if row is None:
            raise LoginRequired
        key = Key(row.credential, row.public_key, row.counter) if row.credential else None
        return Owner(row.actor, row.email, row.generation, key), row.csrf

    def issue(self, token: str, owner: Owner, trial: Trial, intent: Suspension | None) -> None:
        params = _scope(token, owner, trial.id) | _decision(intent)
        params.update(nonce=trial.challenge, enroll=trial.register)
        if not self.db.scalar(
            text("""
                SELECT issue_moderation(:sid,:actor,:generation,:trial,:nonce,:enroll,
                    :store,:host,:name,:revision,:reason)
            """),
            params,
        ):
            raise AccessDenied

    def take(self, token: str, owner: Owner, trial_id: UUID) -> Trial | None:
        row = self.db.execute(
            text("SELECT * FROM take_moderation(:sid,:actor,:generation,:trial)"),
            _scope(token, owner, trial_id),
        ).one_or_none()
        self.pending = Trial(trial_id, row.challenge, row.register) if row else None
        return self.pending

    def register(self, token: str, owner: Owner, trial: Trial, key: Key) -> bool:
        if not trial.register or owner.key is not None:
            return False
        return self._complete(token, owner, trial, key, None) is not None

    def finish(
        self, token: str, owner: Owner, trial: Trial, counter: int, intent: Suspension | None
    ) -> list[Target] | None:
        if trial.register or owner.key is None:
            return None
        key = Key(owner.key.credential, owner.key.public_key, counter)
        return self._complete(token, owner, trial, key, intent)

    def _complete(
        self, token: str, owner: Owner, trial: Trial, key: Key, intent: Suspension | None
    ) -> list[Target] | None:
        if self.pending != trial:
            return None
        self.pending = None
        params = _scope(token, owner, trial.id) | _decision(intent)
        params.update(
            identifier=key.credential,
            material=key.public_key if trial.register else None,
            prior=owner.key.counter if owner.key else None,
            observed=key.counter,
        )
        data = self.db.scalar(
            text("""
                SELECT finish_moderation(:sid,:actor,:generation,:trial,:identifier,:material,
                    :prior,:observed,:store,:host,:name,:revision,:reason)
            """),
            params,
        )
        if data is None:
            return None
        return [
            Target(UUID(item["id"]), item["host"], item["name"], item["revision"]) for item in data
        ]
