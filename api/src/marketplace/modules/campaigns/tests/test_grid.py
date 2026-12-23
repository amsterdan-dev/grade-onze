"""Manufacturing quantities are independent of the financial value returned."""

from dataclasses import replace
from typing import cast
from uuid import UUID, uuid4

import pytest

from marketplace.modules.campaigns.domain.grid import InvalidGrid, Piece, Size, grid


@pytest.mark.parametrize(
    ("reason", "blue", "white", "met"),
    [
        ("blue", 14, 10, True),
        ("white", 15, 9, False),
        ("discount", 15, 10, True),
    ],
)
def test_b2_same_refund_affects_only_the_named_colour(
    reason: str, blue: int, white: int, met: bool
) -> None:
    # Two lines of the same purchase. Each scenario returns the same BRL 100.
    member = uuid4()
    game = Piece(member, uuid4(), "blue", "player", "M", cancelled=int(reason == "blue"))
    training = Piece(member, uuid4(), "white", "player", "P", cancelled=int(reason == "white"))
    others = [
        Piece(uuid4(), uuid4(), "blue", "player", "M", 7),
        Piece(uuid4(), uuid4(), "blue", "player", "M", 7),
        Piece(uuid4(), uuid4(), "white", "player", "P", 9),
    ]
    result = grid("shirts", 10, [*others, game, training])
    assert result.counts == {"blue": blue, "white": white}
    assert result.sizes["blue"]["M"] == blue
    assert result.sizes["white"]["P"] == white
    assert result.missing == {"blue": 0, "white": 10 - white}
    assert result.met is met
    # A replayed provider notice cannot take another unit from this line.
    assert grid("shirts", 10, [*others, game, training, training, game]) == result


def test_d1_a_second_cancellation_cannot_borrow_from_another_line() -> None:
    member = uuid4()
    white = Piece(member, uuid4(), "white", "player", "P", cancelled=1)
    blue = Piece(member, uuid4(), "blue", "player", "M")
    with pytest.raises(InvalidGrid):
        replace(white, cancelled=2)
    assert grid("shirts", 1, [white, blue]).counts == {"blue": 1, "white": 0}


def test_reserve_shirt_shares_the_membership_without_losing_its_line() -> None:
    game = Piece(uuid4(), uuid4(), "blue", "player", "G")
    spare = replace(game, line=uuid4(), group="white", shirt="GG")
    result = grid("shirts", 1, [game, spare])
    assert result.met
    assert {piece.member for piece in result.pieces} == {game.member}
    assert {piece.line for piece in result.pieces} == {game.line, spare.line}
    assert result.sizes["white"]["GG"] == 1
    with pytest.raises(InvalidGrid):
        grid("shirts", 1, [game, replace(game, member=uuid4())])


def kit(member: UUID) -> Piece:
    return Piece(member, uuid4(), "kit", "player", "P", shorts="G", socks="M")


def test_nine_players_and_one_keeper_fulfil_ten_complete_kits() -> None:
    players = [kit(uuid4()) for _ in range(9)]
    keeper = replace(kit(uuid4()), role="keeper", shirt="M", shorts="GG", socks="P")
    assert not grid("kit", 10, players).met
    result = grid("kit", 10, [*players, keeper])
    assert result.met
    assert result.counts == {"kit": 10}
    assert result.sizes["blue"]["P"] == 9
    assert result.sizes["green"]["M"] == 1
    assert result.sizes["shorts"]["G"] == 9
    assert result.sizes["shorts"]["GG"] == 1
    assert result.sizes["socks"]["M"] == 9
    assert result.sizes["socks"]["P"] == 1
    cancelled = grid("kit", 10, [*players, replace(keeper, cancelled=1)])
    assert cancelled.missing == {"kit": 1}
    assert sum(sum(group.values()) for group in cancelled.sizes.values()) == 27


def test_one_complete_kit_per_member() -> None:
    original = kit(uuid4())
    with pytest.raises(InvalidGrid):
        replace(original, socks=None)
    with pytest.raises(InvalidGrid):
        replace(original, shorts=None)
    with pytest.raises(InvalidGrid):
        replace(original, quantity=2)
    with pytest.raises(InvalidGrid):
        grid("kit", 2, [original, replace(original, line=uuid4())])
    with pytest.raises(InvalidGrid):
        grid("shirts", 1, [original])
    with pytest.raises(InvalidGrid):
        replace(original, group="blue")


@pytest.mark.parametrize("size", ["PP", "XG", "m", " G", ""])
def test_all_three_components_must_use_an_offered_size(size: str) -> None:
    original = kit(uuid4())
    malformed = cast(Size, size)
    with pytest.raises(InvalidGrid):
        replace(original, shirt=malformed)
    with pytest.raises(InvalidGrid):
        replace(original, shorts=malformed)
    with pytest.raises(InvalidGrid):
        replace(original, socks=malformed)


def test_minimum_never_combines_the_blue_and_white_shirts() -> None:
    piece = Piece(uuid4(), uuid4(), "blue", "player", "M", quantity=4, cancelled=2)
    result = grid("shirts", 1, [piece])
    assert result.counts == {"blue": 2, "white": 0}
    assert not result.met
    assert not grid("kit", 10, []).met
    with pytest.raises(InvalidGrid):
        grid("shirts", 0, [piece])
    with pytest.raises(InvalidGrid):
        replace(piece, quantity=0, cancelled=0)
