import secrets
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Literal, Protocol
from unicodedata import normalize
from uuid import UUID, uuid4

from .stores import AccessDenied, LoginRequired, Session


@dataclass(frozen=True, slots=True)
class Key:
    credential: bytes = field(repr=False)
    public_key: bytes = field(repr=False)
    counter: int


@dataclass(frozen=True, slots=True)
class Owner:
    actor: UUID
    email: str = field(repr=False)
    generation: int
    key: Key | None


@dataclass(frozen=True, slots=True)
class Trial:
    id: UUID
    challenge: bytes = field(repr=False)
    register: bool


@dataclass(frozen=True, slots=True)
class Member:
    email: str = field(repr=False)
    role: Literal["editor", "viewer"]


@dataclass(frozen=True, slots=True)
class Context:
    host: str
    origin: str
    token: str = field(repr=False)
    csrf: str = field(repr=False)


class TeamStore(Protocol):
    def session(self, token: str) -> Session: ...
    def verify(self, email: str, password: str) -> UUID: ...
    def owner(self, actor: UUID) -> Owner | None: ...
    def issue(self, token: str, owner: Owner, trial: Trial) -> None: ...
    def take(self, token: str, owner: Owner, trial_id: UUID) -> Trial | None: ...
    def register(self, owner: Owner, key: Key) -> bool: ...
    def advance(self, owner: Owner, counter: int) -> bool: ...
    def roster(self, owner: Owner) -> list[Member]: ...


class Authenticator(Protocol):
    def options(self, host: str, owner: Owner, trial: Trial) -> dict[str, object]: ...
    def verify(
        self, context: Context, owner: Owner, trial: Trial, credential: dict[str, object]
    ) -> Key | None: ...


def authorize(repo: TeamStore, context: Context) -> Owner:
    session = repo.session(context.token)
    if not secrets.compare_digest(session.csrf.encode(), context.csrf.encode()):
        raise AccessDenied
    owner = repo.owner(session.actor)
    if owner is None:
        raise AccessDenied
    return owner


class TeamKeys:
    def __init__(
        self,
        transaction: Callable[[str], AbstractContextManager[TeamStore]],
        authenticator: Authenticator,
    ) -> None:
        self.transaction = transaction
        self.authenticator = authenticator

    def available(self, host: str, token: str) -> bool:
        with self.transaction(host) as repo:
            return repo.owner(repo.session(token).actor) is not None

    def begin(self, context: Context, password: str) -> tuple[Trial, dict[str, object]]:
        with self.transaction(context.host) as repo:
            owner = authorize(repo, context)
            try:
                actor = repo.verify(owner.email, normalize("NFC", password))
            except LoginRequired:
                raise AccessDenied from None
            if actor != owner.actor:
                raise AccessDenied
            # Bind the original port and scheme as well as the RP's store hostname.
            nonce = secrets.token_bytes(32) + sha256(context.origin.encode()).digest()
            trial = Trial(uuid4(), nonce, owner.key is None)
            options = self.authenticator.options(context.host, owner, trial)
            repo.issue(context.token, owner, trial)
            return trial, options

    def complete(
        self, context: Context, trial_id: UUID, credential: dict[str, object]
    ) -> list[Member] | None:
        with self.transaction(context.host) as repo:
            owner = authorize(repo, context)
            trial = repo.take(context.token, owner, trial_id)
            if (
                trial is not None
                and trial.register == (owner.key is None)
                and trial.challenge[32:] == sha256(context.origin.encode()).digest()
            ):
                key = self.authenticator.verify(context, owner, trial, credential)
                if key is not None:
                    if trial.register and repo.register(owner, key):
                        return None
                    if (
                        owner.key
                        and key.credential == owner.key.credential
                        and repo.advance(owner, key.counter)
                    ):
                        return repo.roster(owner)
        # An invalid answer consumes the challenge. Raise after committing that decision.
        raise AccessDenied
