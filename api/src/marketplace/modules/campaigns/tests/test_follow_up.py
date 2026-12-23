"""The captain gets work to do, not another member's private statement."""

from uuid import UUID

from ..application.ports import Document, Purchase
from ..application.summary import Summary

one, two, three = UUID(int=1), UUID(int=2), UUID(int=3)
numbers = {two: 7, three: 7}


def campaign() -> Document:
    return {
        "captain": True,
        "editor": False,
        "registration_id": str(one),
        "phase": "open",
        "clock": "2027-01-01T11:59Z",
        "closes_at": "2027-01-01T12:00Z",
        "rules": {"profile": "shirts", "minimum": 1},
        "members": [
            {"id": str(person), "choice": {} if person == one else {"name": "BIA"}}
            for person in (one, two, three)
        ],
    }


def test_only_the_captain_sees_pending_actions_without_ids_or_money() -> None:
    data = campaign()
    orders = (Purchase(three, (), blocked=True, paid=False),)
    assert Summary(data, orders).follow_up(numbers) == [
        {"seat": 1, "number": None, "next_step": "choose_uniform"},
        {"seat": 2, "number": 7, "next_step": "place_order"},
        {"seat": 3, "number": 7, "next_step": "check_order"},
    ]
    for editor in (True, False):
        hidden = data | {"captain": False, "editor": editor}
        assert Summary(hidden, orders).follow_up(numbers) == []


def test_no_nudges_for_finished_orders_or_after_closing() -> None:
    data = campaign()
    orders = (
        Purchase(two, (), blocked=False, paid=False),
        Purchase(three, (), blocked=True, paid=False),
    )
    data["clock"] = data["closes_at"]
    shop = [{"seat": 3, "number": 7, "next_step": "store_review"}]
    assert Summary(data, orders).follow_up(numbers) == shop
    data["clock"] = "2027-01-01T11:59Z"
    for phase in ("review", "released", "refunding"):
        assert Summary(data | {"phase": phase}, orders).follow_up(numbers) == shop
    assert Summary(data | {"phase": "cancelled"}, ()).follow_up(numbers) == []


def test_an_adjustment_on_the_last_cancelled_piece_belongs_to_the_store() -> None:
    orders = (
        Purchase(one, (), blocked=False, paid=True),
        Purchase(two, (), blocked=False, paid=False),
        Purchase(three, (), blocked=True, paid=True),
    )
    assert Summary(campaign(), orders).follow_up(numbers) == [
        {"seat": 3, "number": 7, "next_step": "store_review"},
    ]


def test_an_expired_order_cannot_prompt_an_athlete_after_a_late_confirmation() -> None:
    # The player released the number before the deadline. A late capture now
    # awaits store action while another member holds the same shirt number.
    orders = (
        Purchase(one, (), blocked=True, paid=False),
        Purchase(two, (), blocked=False, paid=True),
        Purchase(three, (), blocked=False, paid=True),
    )
    assert Summary(campaign(), orders).follow_up(numbers) == [
        {"seat": 1, "number": None, "next_step": "store_review"},
    ]
