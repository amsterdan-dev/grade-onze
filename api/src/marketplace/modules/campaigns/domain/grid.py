"""Count the outstanding manufacturing obligations of a single campaign."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

type Profile = Literal["shirts", "kit"]
type Role = Literal["player", "keeper"]
type Group = Literal["blue", "white", "kit"]
type Size = Literal["P", "M", "G", "GG"]

SIZES: tuple[Size, ...] = ("P", "M", "G", "GG")


class InvalidGrid(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Piece:
    """Current snapshot of a paid line, including its cumulative cancellations."""

    member: UUID
    line: UUID
    group: Group
    role: Role
    shirt: Size
    quantity: int = 1
    shorts: Size | None = None
    socks: Size | None = None
    cancelled: int = 0

    def __post_init__(self) -> None:
        if (
            self.role not in ("player", "keeper")
            or self.group not in ("blue", "white", "kit")
            or self.shirt not in SIZES
            or type(self.quantity) is not int
            or type(self.cancelled) is not int
            or self.quantity < 1
            or not 0 <= self.cancelled <= self.quantity
        ):
            raise InvalidGrid
        if self.group == "kit":
            if self.quantity != 1 or self.shorts not in SIZES or self.socks not in SIZES:
                raise InvalidGrid
        elif self.shorts is not None or self.socks is not None:
            raise InvalidGrid

    @property
    def color(self) -> Literal["blue", "green", "white"]:
        if self.group == "kit":
            return "green" if self.role == "keeper" else "blue"
        return self.group

    @property
    def remaining(self) -> int:
        return self.quantity - self.cancelled


@dataclass(frozen=True, slots=True)
class Grid:
    counts: dict[Group, int]
    sizes: dict[str, dict[Size, int]]
    missing: dict[Group, int]
    pieces: tuple[Piece, ...]

    @property
    def met(self) -> bool:
        return not any(self.missing.values())


def size_matrix(profile: Profile) -> dict[str, dict[Size, int]]:
    if profile not in ("shirts", "kit"):
        raise InvalidGrid
    components = ("blue", "green", "shorts", "socks") if profile == "kit" else ("blue", "white")
    return {component: dict.fromkeys(SIZES, 0) for component in components}


def grid(profile: Profile, minimum: int, pieces: Iterable[Piece]) -> Grid:
    if type(minimum) is not int or minimum < 1:
        raise InvalidGrid
    counts: dict[Group, int] = {"kit": 0} if profile == "kit" else {"blue": 0, "white": 0}
    sizes = size_matrix(profile)
    lines: dict[UUID, Piece] = {}
    roles: dict[UUID, Role] = {}
    for piece in pieces:
        if piece.group not in counts:
            raise InvalidGrid
        if piece.line in lines:
            if lines[piece.line] != piece:
                raise InvalidGrid
            continue
        lines[piece.line] = piece
        if not piece.remaining:
            continue
        if piece.member in roles and (profile == "kit" or roles[piece.member] != piece.role):
            raise InvalidGrid
        roles[piece.member] = piece.role
        counts[piece.group] += piece.remaining
        sizes[piece.color][piece.shirt] += piece.remaining
        if piece.shorts is not None and piece.socks is not None:
            sizes["shorts"][piece.shorts] += piece.remaining
            sizes["socks"][piece.socks] += piece.remaining
    missing = {group: max(0, minimum - total) for group, total in counts.items()}
    return Grid(counts, sizes, missing, tuple(lines[key] for key in sorted(lines)))
