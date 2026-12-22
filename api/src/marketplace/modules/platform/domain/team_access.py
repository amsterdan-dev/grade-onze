import re
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID


class InvalidChange(ValueError):
    pass


class Access(StrEnum):
    READER = "reader"
    EDITOR = "editor"
    INACTIVE = "inactive"
    OWNER = "owner"


class Action(StrEnum):
    EDIT = "editar"
    READ = "consultar"
    REMOVE = "remover"
    TRANSFER = "transferir"


@dataclass(frozen=True, slots=True)
class Preview:
    protocol: UUID
    host: str
    owner: UUID
    owner_revision: int
    generation: int
    member: UUID
    member_revision: int
    recipient: str = field(repr=False)
    access: Access


@dataclass(frozen=True, slots=True)
class Change:
    before: Preview
    after: Access
    reference: str


def resulting_access(action: Action) -> Access:
    return {
        Action.READ: Access.READER,
        Action.EDIT: Access.EDITOR,
        Action.REMOVE: Access.INACTIVE,
        Action.TRANSFER: Access.OWNER,
    }[action]


def confirm(before: Preview, action: Action, reference: str, phrase: str) -> Change:
    if before.member == before.owner or before.access not in {Access.READER, Access.EDITOR}:
        raise InvalidChange
    if not re.fullmatch(r"FIC-[0-9]{6}", reference):
        raise InvalidChange
    if phrase != f"{action.value} {before.host} {before.recipient}":
        raise InvalidChange

    after = resulting_access(action)
    if after == before.access:
        raise InvalidChange
    return Change(before, after, reference)
