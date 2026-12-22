import json
import secrets
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Literal, Protocol
from unicodedata import normalize
from uuid import UUID, uuid4

from ..domain.team_access import (
    Access,
    Action,
    Change,
    InvalidChange,
    Preview,
    confirm,
    resulting_access,
)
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
    preview: UUID = field(repr=False)


@dataclass(frozen=True, slots=True)
class Intent:
    preview: UUID = field(repr=False)
    host: str
    recipient: str = field(repr=False)
    action: Action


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
    def preview(self, owner: Owner, ticket: UUID) -> Preview | None: ...
    def issue_change(
        self, token: str, owner: Owner, trial: Trial, ticket: UUID, change: Change
    ) -> None: ...
    def apply(self, owner: Owner, counter: int, ticket: UUID, after: Access) -> str | None: ...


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


def reauthenticate(repo: TeamStore, context: Context, password: str) -> Owner:
    owner = authorize(repo, context)
    try:
        actor = repo.verify(owner.email, normalize("NFC", password))
    except LoginRequired:
        raise AccessDenied from None
    if actor != owner.actor:
        raise AccessDenied
    return owner


def binding(context: Context, intent: Intent | None = None) -> bytes:
    # Include the exact port and scheme in addition to the relying party.
    origin = sha256(context.origin.encode()).digest()
    if intent is None:
        return origin
    fields = [str(intent.preview), intent.host, intent.recipient, intent.action.value]
    return origin + sha256(json.dumps(fields, separators=(",", ":")).encode()).digest()


def challenge(context: Context, owner: Owner, intent: Intent | None = None) -> Trial:
    nonce = secrets.token_bytes(32) + binding(context, intent)
    return Trial(uuid4(), nonce, owner.key is None)


class TeamKeys:
    def __init__(
        self,
        transaction: Callable[[str], AbstractContextManager[TeamStore]],
        authenticator: Authenticator,
        write: Callable[[str], AbstractContextManager[TeamStore]] | None = None,
    ) -> None:
        self.transaction = transaction
        self.write = write or transaction
        self.authenticator = authenticator

    def available(self, host: str, token: str) -> bool:
        with self.transaction(host) as repo:
            return repo.owner(repo.session(token).actor) is not None

    def begin(self, context: Context, password: str) -> tuple[Trial, dict[str, object]]:
        with self.transaction(context.host) as repo:
            owner = reauthenticate(repo, context, password)
            trial = challenge(context, owner)
            options = self.authenticator.options(context.host, owner, trial)
            repo.issue(context.token, owner, trial)
            return trial, options

    def begin_change(
        self, context: Context, password: str, intent: Intent
    ) -> tuple[Trial, dict[str, object]]:
        with self.transaction(context.host) as repo:
            owner = reauthenticate(repo, context, password)
            if owner.key is None or intent.host != context.host:
                raise AccessDenied
            before = repo.preview(owner, intent.preview)
            if (
                before is None
                or before.owner != owner.actor
                or before.generation != owner.generation
            ):
                raise AccessDenied
            reference = f"FIC-{secrets.randbelow(1_000_000):06d}"
            try:
                change = confirm(
                    before,
                    intent.action,
                    reference,
                    f"{intent.action.value} {intent.host} {intent.recipient}",
                )
            except InvalidChange:
                raise AccessDenied from None
            trial = challenge(context, owner, intent)
            options = self.authenticator.options(context.host, owner, trial)
            repo.issue_change(context.token, owner, trial, intent.preview, change)
            return trial, options

    def _answer(
        self,
        repo: TeamStore,
        context: Context,
        owner: Owner,
        trial_id: UUID,
        credential: dict[str, object],
        intent: Intent | None = None,
    ) -> Key | None:
        trial = repo.take(context.token, owner, trial_id)
        if (
            trial is None
            or trial.register != (owner.key is None)
            or not secrets.compare_digest(trial.challenge[32:], binding(context, intent))
        ):
            return None
        answer = self.authenticator.verify(context, owner, trial, credential)
        if answer and owner.key and answer.credential != owner.key.credential:
            return None
        return answer

    def complete(
        self, context: Context, trial_id: UUID, credential: dict[str, object]
    ) -> list[Member] | None:
        with self.transaction(context.host) as repo:
            owner = authorize(repo, context)
            key = self._answer(repo, context, owner, trial_id, credential)
            if key is not None:
                if owner.key is None and repo.register(owner, key):
                    return None
                if owner.key and repo.advance(owner, key.counter):
                    return repo.roster(owner)
        # An invalid answer consumes the challenge. Raise after committing that decision.
        raise AccessDenied

    def complete_change(
        self, context: Context, trial_id: UUID, credential: dict[str, object], intent: Intent
    ) -> str:
        with self.write(context.host) as repo:
            owner = authorize(repo, context)
            key = self._answer(repo, context, owner, trial_id, credential, intent)
            if owner.key and key and intent.host == context.host:
                receipt = repo.apply(
                    owner, key.counter, intent.preview, resulting_access(intent.action)
                )
                if receipt is not None:
                    return receipt
        raise AccessDenied
