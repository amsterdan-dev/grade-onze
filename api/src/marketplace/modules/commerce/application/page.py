from dataclasses import dataclass
from typing import Protocol


class Coded(Protocol):
    @property
    def sku(self) -> str: ...


PAGE_SIZE = 12


@dataclass(frozen=True, slots=True)
class Page[T: Coded]:
    items: list[T]
    next_after: str | None


def page[T: Coded](rows: list[T]) -> Page[T]:
    """Use the last visible code as the exclusive cursor, never the lookahead row."""
    return Page(rows[:PAGE_SIZE], rows[PAGE_SIZE - 1].sku if len(rows) > PAGE_SIZE else None)
