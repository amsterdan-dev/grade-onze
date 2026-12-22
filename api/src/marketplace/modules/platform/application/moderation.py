import json
import secrets
from collections.abc import Callable
from contextlib import AbstractContextManager
from hashlib import sha256
from typing import Protocol
from unicodedata import normalize
from uuid import UUID, uuid4

from ..domain.moderation import Suspension, Target
from .stores import AccessDenied
from .team_keys import Authenticator, Context, Key, Owner, Trial


class OperatorSource(Protocol):
    def operator(self, token: str) -> tuple[Owner, str]: ...


class Desk(OperatorSource, Protocol):
    def verify(self, email: str, password: str) -> UUID: ...
    def start(self, actor: UUID, token: str, csrf: str) -> None: ...
    def end(self, token: str) -> None: ...
    def issue(self, token: str, owner: Owner, trial: Trial, intent: Suspension | None) -> None: ...
    def take(self, token: str, owner: Owner, trial_id: UUID) -> Trial | None: ...
    def register(self, token: str, owner: Owner, trial: Trial, key: Key) -> bool: ...
    def finish(
        self, token: str, owner: Owner, trial: Trial, counter: int, intent: Suspension | None
    ) -> list[Target] | None: ...


def authorize(repo: OperatorSource, context: Context) -> Owner:
    operator, csrf = repo.operator(context.token)
    if not secrets.compare_digest(csrf.encode(), context.csrf.encode()):
        raise AccessDenied
    return operator


def binding(context: Context, operator: Owner, intent: Suspension | None) -> bytes:
    # Include the exact, displayed identity even when two shops share a name.
    scope = [
        "moderation-v1",
        context.host,
        context.origin,
        context.token,
        str(operator.actor),
        operator.generation,
    ]
    if intent is not None:
        store = intent.target
        scope.extend(
            ["suspend", str(store.id), store.host, store.name, store.revision, intent.reason.value]
        )
    else:
        scope.append("register" if operator.key is None else "list")
    return sha256(json.dumps(scope, separators=(",", ":")).encode()).digest()


class Moderation:
    def __init__(
        self, transaction: Callable[[], AbstractContextManager[Desk]], device: Authenticator
    ) -> None:
        self.transaction = transaction
        self.device = device

    def login(self, email: str, password: str, old: str) -> tuple[str, str]:
        with self.transaction() as repo:
            actor = repo.verify(email.strip().casefold(), normalize("NFC", password))
            if old:
                repo.end(old)
            token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            repo.start(actor, token, csrf)
            return token, csrf

    def logout(self, context: Context) -> None:
        with self.transaction() as repo:
            authorize(repo, context)
            repo.end(context.token)

    def begin(self, context: Context, intent: Suspension | None) -> tuple[Trial, dict[str, object]]:
        with self.transaction() as repo:
            operator = authorize(repo, context)
            if operator.key is None and intent is not None:
                raise AccessDenied
            challenge = secrets.token_bytes(32) + binding(context, operator, intent)
            trial = Trial(uuid4(), challenge, operator.key is None)
            options = self.device.options(context.host, operator, trial)
            repo.issue(context.token, operator, trial, intent)
            return trial, options

    def complete(
        self,
        context: Context,
        trial_id: UUID,
        credential: dict[str, object],
        intent: Suspension | None,
    ) -> list[Target] | None:
        with self.transaction() as repo:
            operator = authorize(repo, context)
            trial = repo.take(context.token, operator, trial_id)
            if (
                trial
                and trial.register == (operator.key is None)
                and secrets.compare_digest(trial.challenge[32:], binding(context, operator, intent))
            ):
                answer = self.device.verify(context, operator, trial, credential)
                if (
                    answer
                    and operator.key is None
                    and intent is None
                    and repo.register(context.token, operator, trial, answer)
                ):
                    return None
                if answer and operator.key and answer.credential == operator.key.credential:
                    result = repo.finish(context.token, operator, trial, answer.counter, intent)
                    if result is not None:
                        return result
        # Commit consumption even on verification failure or stale scope.
        raise AccessDenied
