from dataclasses import dataclass
from uuid import UUID

from .suspension import Reason


@dataclass(frozen=True, slots=True)
class Target:
    id: UUID
    host: str
    name: str
    revision: int


@dataclass(frozen=True, slots=True)
class Suspension:
    target: Target
    reason: Reason
