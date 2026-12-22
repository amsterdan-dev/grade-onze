import re
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class InvalidDecision(ValueError):
    pass


class Verdict(StrEnum):
    APPROVE = "approved"
    DECLINE = "declined"


@dataclass(frozen=True, slots=True)
class Dossier:
    protocol: UUID
    name: str
    address: str
    confirmation: int


@dataclass(frozen=True, slots=True)
class Decision:
    dossier: Dossier
    evidence: str
    verdict: Verdict


def decide(dossier: Dossier, address: str, evidence: str, choice: str) -> Decision:
    if dossier.address != address or not re.fullmatch(r"FIC-[0-9]{6}", evidence):
        raise InvalidDecision
    match choice:
        case "aprovar":
            verdict = Verdict.APPROVE
        case "recusar":
            verdict = Verdict.DECLINE
        case _:
            raise InvalidDecision
    return Decision(dossier, evidence, verdict)
