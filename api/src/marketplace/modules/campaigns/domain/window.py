"""An acceptance or a payment at the deadline is already late."""

from datetime import datetime
from typing import Literal
from unicodedata import normalize

type Phase = Literal["draft", "open", "review", "released", "refunding", "cancelled"]


class CampaignConflict(Exception):
    pass


class CampaignDenied(Exception):
    pass


def check(condition: object) -> None:
    if not condition:
        raise CampaignConflict


def choose(phase: Phase, now: datetime, deadline: datetime, ordered: bool) -> bool:
    check(phase == "open" and now < deadline and not ordered)
    return True


def confirmed_name(raw: str) -> str:
    name = normalize("NFC", " ".join(raw.split()).upper())
    check(1 <= len(name) <= 20 and name[0].isalpha() and name[-1].isalpha())
    check(all(ch.isalpha() or ch in " -'" for ch in name))
    return name


def close(phase: Phase, now: datetime, deadline: datetime, met: bool, blocked: bool) -> Phase:
    check(phase in ("open", "review"))
    if phase == "open":
        check(now >= deadline or (met and not blocked))
    # The store has retired overdue charges. A blocked refund still belongs
    # to the ledger, but it cannot supply a missing shirt.
    if not met and (now >= deadline or not blocked):
        return "refunding"
    return "review"
