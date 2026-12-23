"""Numbers are issued to a membership. The exclusive policy belongs to its campaign."""

import re
from collections.abc import Iterable


class InvalidNumber(ValueError):
    pass


class NumberTaken(Exception):
    """Another member still owns the exclusive number."""


def normalize_number(raw: int | str) -> int:
    if type(raw) is int:
        value = raw
    elif isinstance(raw, str) and re.fullmatch(r"[0-9]{1,3}", raw):
        value = int(raw)
    else:
        raise InvalidNumber
    if not 1 <= value <= 99:
        raise InvalidNumber
    return value


def alternatives(numbers: Iterable[int], limit: int = 3) -> list[int]:
    occupied = set(numbers)
    return [candidate for candidate in range(1, 100) if candidate not in occupied][: max(limit, 0)]
