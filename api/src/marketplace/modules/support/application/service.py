"""Access always precedes a replay. Keep the authorization window in the database."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

from ..domain.case import Case, SupportDenied

type Data = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Identity:
    token: str
    csrf: str


class Desk(Protocol):
    def login(self, host: str | None, email: str, password: str, old: str) -> tuple[str, Data]: ...
    def session(self, identity: Identity | str) -> Data: ...
    def logout(self) -> None: ...
    def queue(self) -> list[Data]: ...
    def select(self, store: UUID, order: UUID) -> Data: ...
    def replay(self, key: UUID, command: Data) -> bool: ...
    def save(self, key: UUID, command: Data) -> None: ...
    def incident(self, key: UUID, command: Data) -> Data: ...
    def check(self, password: str) -> None: ...
    def inspect(self) -> Data: ...
    def change(self, key: UUID, command: Data, detail: Data) -> None: ...


class Service:
    def __init__(self, transaction: Callable[[], AbstractContextManager[Desk]]) -> None:
        self.transaction = transaction

    def login(self, host: str | None, email: str, password: str, old: str) -> tuple[str, Data]:
        with self.transaction() as desk:
            return desk.login(host, email.strip().lower(), password, old)

    def read(self, token: str) -> Data:
        with self.transaction() as desk:
            return desk.session(token)

    def logout(self, identity: Identity) -> None:
        with self.transaction() as desk:
            desk.session(identity)
            desk.logout()

    def queue(self, identity: Identity) -> list[Data]:
        with self.transaction() as desk:
            desk.session(identity)
            return desk.queue()

    def incident(self, identity: Identity, key: UUID, command: Data, password: str) -> Data:
        with self.transaction() as desk:
            session = desk.session(identity)
            if session["role"] != "agent" or not command["verified"]:
                raise SupportDenied
            desk.check(password)
            return desk.incident(key, command)

    def order(
        self,
        identity: Identity,
        store: UUID,
        order: UUID,
        request: tuple[UUID, Data, str] | None = None,
    ) -> Data:
        with self.transaction() as desk:
            session = desk.session(identity)
            item = desk.select(store, order)
            if request is None:
                if not item["accessible"]:
                    raise SupportDenied
                return desk.inspect()
            key, command, password = request
            action = command["action"]
            ref = UUID(item["case_id"]) if item["case_id"] else None
            case = Case(
                session["role"],
                ref,
                item["case_state"],
                item["security"],
                item["accessible"],
                item["delivered"],
            )
            if action == "access":
                case.permit(action, command["case_id"], verified=command["verified"])
                desk.check(password)
            elif not case.accessible:
                raise SupportDenied
            if desk.replay(key, command):
                # Replaying a receipt never extends the permission it granted.
                if not case.accessible:
                    raise SupportDenied
                return desk.inspect()
            if action == "resolve":
                detail = desk.inspect()
                payment = detail["payment"]
                case.ensure_resolvable(
                    command["case_id"],
                    payment["pending_cents"],
                    payment["disputed_cents"],
                    charge=detail["charge_state"],
                )
            elif action != "access":
                case.permit(action, command["case_id"])
                if action not in {"open", "rate"}:
                    desk.change(key, command, desk.inspect())
            desk.save(key, command)
            return desk.inspect()
