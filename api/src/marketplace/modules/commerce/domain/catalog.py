import re
from dataclasses import dataclass
from typing import Literal
from unicodedata import normalize

from .purchase import SIZES


class InvalidCatalog(Exception):
    pass


class CatalogConflict(Exception):
    pass


SKU_PATTERN = r"^[A-Z0-9]+(-[A-Z0-9]+)*$"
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
    sizes: tuple[str, ...] = SIZES
    held: bool = False

    def apply(self, command: Change) -> Catalog:
        if command.revision != self.revision or self.revision >= MAX_REVISION:
            raise CatalogConflict
        match command.action:
            case "save":
                published, draft = self.published, command.entry
            case "publish":
                if self.held or self.draft is None or self.draft == self.published:
                    raise CatalogConflict
                published, draft = self.draft, None
            case "withdraw":
                if self.published is None:
                    raise CatalogConflict
                published, draft = None, self.draft or self.published
        return Catalog(self.sku, self.revision + 1, published, draft, self.sizes, self.held)


@dataclass(frozen=True, slots=True)
class Create:
    sku: str
    entry: Entry
    sizes: tuple[str, ...]

    def __post_init__(self) -> None:
        if not 3 <= len(self.sku) <= 48 or not re.fullmatch(SKU_PATTERN, self.sku):
            raise InvalidCatalog
        ordered = tuple(size for size in SIZES if size in self.sizes)
        if not ordered or len(ordered) != len(self.sizes):
            raise InvalidCatalog
        object.__setattr__(self, "sizes", ordered)

    def draft(self) -> Catalog:
        return Catalog(self.sku, 1, None, self.entry, self.sizes)


@dataclass(frozen=True, slots=True)
class Record:
    command: Change | Create
    result: Catalog
