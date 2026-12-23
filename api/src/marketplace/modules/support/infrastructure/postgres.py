"""A central session can address only a purchase owned or explicitly assigned."""

import json
import secrets
from hashlib import sha256
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import Connection, text

from ..application.service import Data, Identity
from ..domain.case import SignedOut, SupportDenied, Unavailable


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


class Journal:
    def __init__(self, db: Connection, hasher: PasswordHasher, fallback: str) -> None:
        self.db = db
        self.hasher = hasher
        self.fallback = fallback
        self.params: Data = {}

    def call(self, sql: str, **values: object) -> Data:
        result = self.db.scalar(text(sql), self.params | values)
        if not isinstance(result, dict):
            raise Unavailable
        return result

    def verify(self, encoded: str | None, password: str) -> None:
        try:
            self.hasher.verify(encoded or self.fallback, password)
        except VerifyMismatchError as exc:
            raise SignedOut from exc
        if not encoded:
            raise SignedOut

    def login(self, host: str | None, email: str, password: str, old: str) -> tuple[str, Data]:
        candidate = self.call("SELECT support_candidate(:host,:mail)", host=host, mail=email)
        self.verify(candidate.get("proof"), password)
        token = secrets.token_urlsafe(32)
        session = self.call(
            "SELECT support_start(:host,:mail,:actor,:proof,:sid,:csrf,:old)",
            host=host,
            mail=email,
            actor=candidate["actor"],
            proof=candidate["proof"],
            sid=digest(token),
            csrf=secrets.token_urlsafe(32),
            old=digest(old),
        )
        return token, session

    def session(self, identity: Identity | str) -> Data:
        token = identity if isinstance(identity, str) else identity.token
        self.params = {"sid": digest(token)}
        value = self.db.scalar(text("SELECT support_user(:sid)"), self.params)
        if not isinstance(value, dict):
            raise SignedOut
        if not isinstance(identity, str) and not secrets.compare_digest(
            value["csrf"].encode(), identity.csrf.encode()
        ):
            raise SupportDenied
        return value

    def check(self, password: str) -> None:
        proof = self.db.scalar(text("SELECT support_proof(:sid)"), self.params)
        try:
            self.verify(proof, password)
        except SignedOut as exc:
            raise SupportDenied from exc

    def logout(self) -> None:
        self.db.execute(text("SELECT support_end(:sid)"), self.params)

    def queue(self) -> list[Data]:
        return list(self.db.scalars(text("SELECT support_directory(:sid,NULL,NULL)"), self.params))

    def select(self, store: UUID, order: UUID) -> Data:
        self.params.update(shop=store, ord=order)
        return self.call("SELECT support_target(:sid,:shop,:ord)")

    def replay(self, key: UUID, command: Data) -> bool:
        self.params["key"] = key
        self.params["body"] = json.dumps(command, default=str, sort_keys=True)
        return bool(
            self.db.scalar(
                text("SELECT support_replay(:sid,:shop,:ord,:key,CAST(:body AS jsonb))"),
                self.params,
            )
        )

    def save(self, key: UUID, command: Data) -> None:
        self.db.execute(
            text("SELECT support_record(:sid,:shop,:ord,:key,CAST(:body AS jsonb))"), self.params
        )

    def incident(self, key: UUID, command: Data) -> Data:
        return self.call(
            "SELECT support_incident(:sid,:op,CAST(:body AS jsonb))",
            op=key,
            body=json.dumps(command, sort_keys=True),
        )

    def detail(self) -> Data:
        return self.call("SELECT support_detail(:sid,:shop,:ord)")

    def cancel(self, line: UUID, units: int, key: UUID) -> None:
        self.db.execute(
            text("SELECT support_cancel(:sid,:shop,:ord,:line,:units,:key)"),
            self.params | {"line": line, "units": units, "key": key},
        )
