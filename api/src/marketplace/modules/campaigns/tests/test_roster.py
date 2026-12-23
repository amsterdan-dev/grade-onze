"""Numbers belong to the membership, independently of garment colour."""

import pytest

from marketplace.modules.campaigns.domain.roster import (
    InvalidNumber,
    alternatives,
    normalize_number,
)


@pytest.mark.parametrize(("raw", "expected"), [("010", 10), ("01", 1), ("99", 99), (10, 10)])
def test_competing_values_normalize_before_the_assignment(raw: int | str, expected: int) -> None:
    assert normalize_number(raw) == expected


@pytest.mark.parametrize(
    "raw", ["", "000", " 10", "10 ", "-1", "+1", "1.0", "\uff11\uff12", "10a", -1, 0, 100, True]
)
def test_numbers_require_ascii_digits_between_1_and_99(raw: int | str) -> None:
    with pytest.raises(InvalidNumber):
        normalize_number(raw)


def test_competing_requests_exclude_a_taken_ten_from_their_alternatives() -> None:
    in_use = [*range(1, 9), normalize_number("010"), normalize_number("10")]
    assert alternatives(in_use) == [9, 11, 12]
    assert alternatives(in_use, 1) == [9]
    assert alternatives(range(1, 100)) == []
