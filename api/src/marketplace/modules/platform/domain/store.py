import unicodedata
from dataclasses import dataclass, replace
from uuid import UUID


class InvalidName(ValueError):
    pass


class Outdated(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Store:
    id: UUID
    name: str
    revision: int

    @property
    def tag(self) -> str:
        return f'"store-{self.id}-{self.revision}"'

    def rename(self, name: str, expected: str) -> Store:
        if self.tag != expected:
            raise Outdated
        return replace(self, name=public_name(name), revision=self.revision + 1)


def public_name(name: str) -> str:
    title = unicodedata.normalize("NFC", name.strip())
    if not 1 <= len(title) <= 80 or any(
        unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in name
    ):
        raise InvalidName
    return title
