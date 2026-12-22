from dataclasses import dataclass
from typing import Literal
from unicodedata import normalize


class InvalidCatalog(Exception):
    pass


class CatalogConflict(Exception):
    pass


Action = Literal["save", "publish", "withdraw"]
MAX_CENTS = 9_999_999
MAX_REVISION = 9_007_199_254_740_991


@dataclass(frozen=True, slots=True)
class Entry:
    name: str
    unit_cents: int

    def __post_init__(self) -> None:
        name = normalize("NFC", " ".join(self.name.split()))
        if not self.name.isprintable() or not 3 <= len(name) <= 80:
            raise InvalidCatalog
        if type(self.unit_cents) is not int or not 1 <= self.unit_cents <= MAX_CENTS:
            raise InvalidCatalog
        object.__setattr__(self, "name", name)


@dataclass(frozen=True, slots=True)
class Change:
    action: Action
    revision: int
    entry: Entry | None

    def __post_init__(self) -> None:
        if type(self.revision) is not int or not 1 <= self.revision <= MAX_REVISION:
            raise InvalidCatalog
        if self.action not in ("save", "publish", "withdraw"):
            raise InvalidCatalog
        if (self.action == "save") != (self.entry is not None):
            raise InvalidCatalog


@dataclass(frozen=True, slots=True)
class Catalog:
    sku: str
    revision: int
    published: Entry | None
    draft: Entry | None

    def apply(self, command: Change) -> Catalog:
        if command.revision != self.revision or self.revision >= MAX_REVISION:
            raise CatalogConflict
        match command.action:
            case "save":
                published, draft = self.published, command.entry
            case "publish":
                if self.draft is None or self.draft == self.published:
                    raise CatalogConflict
                published, draft = self.draft, None
            case "withdraw":
                if self.published is None:
                    raise CatalogConflict
                published, draft = None, self.draft or self.published
        return Catalog(self.sku, self.revision + 1, published, draft)


@dataclass(frozen=True, slots=True)
class Record:
    command: Change
    result: Catalog
