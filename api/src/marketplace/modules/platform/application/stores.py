import secrets
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol
from unicodedata import normalize
from uuid import UUID

from ..domain.store import Store


class AccessDenied(Exception):
    pass


class LoginRequired(Exception):
    pass


class UnknownStore(Exception):
    pass


class KeyConflict(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Edit:
    key: UUID
    tag: str
    name: str


@dataclass(frozen=True, slots=True)
class Receipt:
    author: UUID
    command: Edit
    result: Store

    @property
    def key(self) -> UUID:
        return self.command.key


class Edits(Protocol):
    def session(self, token: str) -> Session: ...
    def lock(self) -> Store: ...
    def find(self, author: UUID, key: UUID) -> Receipt | None: ...
    def save(self, receipt: Receipt) -> None: ...


def edit_store(repository: Edits, command: Edit, token: str, csrf: str) -> Store:
    session = repository.session(token)
    if not session.can_edit or not secrets.compare_digest(csrf.encode(), session.csrf.encode()):
        raise AccessDenied
    author = session.actor
    current = repository.lock()
    previous = repository.find(author, command.key)
    if previous is not None:
        if previous.command != command:
            raise KeyConflict
        return previous.result

    updated = current.rename(command.name, command.tag)
    repository.save(Receipt(author, command, updated))
    return updated


@dataclass(frozen=True, slots=True)
class Session:
    actor: UUID
    csrf: str
    can_edit: bool


class Repository(Edits, Protocol):
    def read(self) -> Store: ...
    def verify(self, email: str, password: str) -> UUID: ...
    def start(self, actor: UUID, token: str, csrf: str) -> None: ...
    def end(self, token: str) -> None: ...


class Stores:
    def __init__(self, transaction: Callable[[str], AbstractContextManager[Repository]]) -> None:
        self.transaction = transaction

    def storefront(self, host: str) -> str:
        with self.transaction(host) as repo:
            return repo.read().name

    def login(self, host: str, email: str, password: str, old: str) -> tuple[str, str]:
        with self.transaction(host) as repo:
            actor = repo.verify(email.strip().casefold(), normalize("NFC", password))
            if old:
                repo.end(old)
            token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            repo.start(actor, token, csrf)
            return token, csrf

    def current(self, host: str, token: str) -> Session:
        with self.transaction(host) as repo:
            return repo.session(token)

    def logout(self, host: str, token: str, csrf: str) -> None:
        with self.transaction(host) as repo:
            session = repo.session(token)
            if not secrets.compare_digest(csrf.encode(), session.csrf.encode()):
                raise AccessDenied
            repo.end(token)

    def settings(self, host: str, token: str) -> tuple[Store, str]:
        with self.transaction(host) as repo:
            session = repo.session(token)
            if not session.can_edit:
                raise AccessDenied
            return repo.read(), session.csrf

    def rename(self, host: str, command: Edit, token: str, csrf: str) -> Store:
        with self.transaction(host) as repo:
            return edit_store(repo, command, token, csrf)
