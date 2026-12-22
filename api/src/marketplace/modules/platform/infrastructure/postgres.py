import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import Connection, Engine, text

from ..application.stores import (
    Edit,
    LoginRequired,
    Receipt,
    Repository,
    Session,
    UnknownStore,
)
from ..domain.store import Store


def digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


class Postgres:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.hasher = PasswordHasher()
        self.fallback = self.hasher.hash(secrets.token_urlsafe(32))

    @contextmanager
    def transaction(self, host: str) -> Iterator[Repository]:
        with self.engine.begin() as db:
            store_id = db.scalar(
                text("SELECT store_id FROM active_hosts WHERE host=:host"), {"host": host}
            )
            if store_id is None:
                raise UnknownStore
            db.execute(
                text("SELECT set_config('app.store_id',:store,true)"), {"store": str(store_id)}
            )
            yield StoreRepository(self, db, store_id)


class StoreRepository:
    def __init__(self, pg: Postgres, db: Connection, store_id: UUID) -> None:
        self.pg = pg
        self.db = db
        self.id = store_id

    def read(self) -> Store:
        return self._read(False)

    def lock(self) -> Store:
        return self._read(True)

    def _read(self, lock: bool) -> Store:
        sql = "SELECT name, revision FROM stores WHERE store_id=:id"
        if lock:
            sql += " FOR UPDATE"
        name, revision = self.db.execute(text(sql), {"id": self.id}).one()
        return Store(self.id, name, revision)

    def verify(self, email: str, password: str) -> UUID:
        member = self.db.execute(
            text("""
            SELECT actor,password_hash FROM members WHERE store_id=:id AND email=:email
        """),
            {"id": self.id, "email": email},
        ).one_or_none()
        try:
            self.pg.hasher.verify(member.password_hash if member else self.pg.fallback, password)
        except VerifyMismatchError as error:
            raise LoginRequired from error
        if member is None:
            raise LoginRequired
        actor: UUID = member.actor
        return actor

    def start(self, actor: UUID, token: str, csrf: str) -> None:
        self.db.execute(
            text("""
            INSERT INTO sessions(store_id,actor,token,csrf) VALUES(:id,:actor,:token,:csrf)
        """),
            {"id": self.id, "actor": actor, "token": digest(token), "csrf": csrf},
        )

    def session(self, token: str) -> Session:
        if not token:
            raise LoginRequired
        row = self.db.execute(
            text("""
            UPDATE sessions s SET last_seen=now() FROM members m
            WHERE s.store_id=:id AND m.store_id=s.store_id AND s.actor=m.actor
              AND s.token=:token AND s.started>now()-interval '8 hours'
              AND s.last_seen>now()-interval '30 minutes'
            RETURNING s.actor,s.csrf,m.can_edit
        """),
            {"id": self.id, "token": digest(token)},
        ).one_or_none()
        if row is None:
            raise LoginRequired
        return Session(row.actor, row.csrf, row.can_edit)

    def end(self, token: str) -> None:
        self.db.execute(
            text("DELETE FROM sessions WHERE store_id=:id AND token=:token"),
            {"id": self.id, "token": digest(token)},
        )

    def find(self, author: UUID, key: UUID) -> Receipt | None:
        row = self.db.execute(
            text("""
            SELECT expected_tag,requested_name,saved_name,saved_revision FROM rename_receipts
            WHERE store_id=:id AND actor=:actor AND operation=:key
        """),
            {"id": self.id, "actor": author, "key": key},
        ).one_or_none()
        if row is None:
            return None
        return Receipt(
            author,
            Edit(key, row.expected_tag, row.requested_name),
            Store(self.id, row.saved_name, row.saved_revision),
        )

    def save(self, receipt: Receipt) -> None:
        values = {
            "id": self.id,
            "actor": receipt.author,
            "key": receipt.key,
            "expected": receipt.command.tag,
            "requested": receipt.command.name,
            "name": receipt.result.name,
            "revision": receipt.result.revision,
        }
        self.db.execute(
            text("""
            UPDATE stores SET name=:name,revision=:revision WHERE store_id=:id
        """),
            values,
        )
        self.db.execute(
            text("""
            INSERT INTO rename_receipts
              (store_id,actor,operation,expected_tag,requested_name,saved_name,saved_revision)
            VALUES (:id,:actor,:key,:expected,:requested,:name,:revision)
        """),
            values,
        )
