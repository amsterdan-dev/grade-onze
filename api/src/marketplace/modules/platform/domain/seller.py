import re
from dataclasses import dataclass

from .store import public_name


class InvalidLabel(ValueError):
    pass


RESERVED = frozenset(
    {
        "admin",
        "api",
        "assets",
        "auth",
        "central",
        "conta",
        "equipe",
        "localhost",
        "mail",
        "painel",
        "platform",
        "postmaster",
        "smtp",
        "static",
        "status",
        "suporte",
        "www",
    }
)


def store_label(value: str) -> str:
    label = value.strip().lower()
    if not value.isascii() or not 3 <= len(label) <= 40:
        raise InvalidLabel
    if label in RESERVED or not re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*", label):
        raise InvalidLabel
    return label


@dataclass(frozen=True, slots=True)
class Proposal:
    name: str
    address: str
    contact: str

    @classmethod
    def prepare(cls, name: str, label: str, suffix: str, contact: str) -> Proposal:
        return cls(public_name(name), store_label(label) + "." + suffix, contact)
