from uuid import UUID

import pytest

from marketplace.modules.commerce.application.carts import Product
from marketplace.modules.commerce.application.marketplace import Marketplace
from marketplace.modules.commerce.domain.cart import InvalidCart
from marketplace.modules.commerce.domain.purchase import Offer


def test_cursor_is_exclusive_for_one_store_only_and_can_resume_after_suspension() -> None:
    visited: list[tuple[str, str | None]] = []
    suspended: set[str] = set()

    def shelf(host: str, query: str | None, after: str | None) -> tuple[str, list[Product]] | None:
        visited.append((host, after))
        if host in suspended:
            return None
        assert query == "Orla"
        codes = [f"ORLA-{i:02d}" for i in range(13)]
        return "Orla", [
            Product(Offer(UUID(int=1), sku, "Orla", 1, 1000), ())
            for sku in codes
            if after is None or sku > after
        ]

    market = Marketplace(("b", "a", "a"), shelf)
    first = market.browse(" Orla ")
    assert len(first.items) == 12
    assert first.next_after == "a/ORLA-11"
    assert visited == [("a", None)]
    second = market.browse("Orla", first.next_after)
    assert second.items[0].product.sku == "ORLA-12"
    assert second.items[1].product.sku == "ORLA-00"
    assert second.next_after == "b/ORLA-10"
    last = market.browse("Orla", second.next_after)
    assert last.next_after is None
    all_items = first.items + second.items + last.items
    assert len({(row.host, row.product.sku) for row in all_items}) == len(all_items) == 26
    suspended.add("a")
    assert {row.host for row in market.browse("Orla", first.next_after).items} == {"b"}


@pytest.mark.parametrize("cursor", ["", "b/AB", "b/A:B", "a/AAA", "b/AAA/BBB", "b/" + "A" * 49])
def test_invalid_cursors_cannot_select_an_unrelated_store(cursor: str) -> None:
    market = Marketplace(("b",), lambda *_: pytest.fail("cursor reached repository"))
    with pytest.raises(InvalidCart):
        market.browse(after=cursor)
