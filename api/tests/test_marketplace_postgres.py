"""Only a visit to the central host can combine two public shelves."""

import pytest
from fastapi.testclient import TestClient

from marketplace.bootstrap.api import app
from marketplace.modules.platform.tests.test_stores_http import AURORA, MARE

pytestmark = pytest.mark.integration
central = "https://central.localhost"
market = "/api/marketplace"


def test_each_listing_is_the_same_offer_as_on_its_own_public_shelf() -> None:
    with TestClient(app, base_url=central) as visitor:
        result = visitor.get(market, params={"q": "orla-27"})
        assert result.status_code == 200
        assert "no-store" in result.headers["cache-control"]
        assert "set-cookie" not in result.headers
        a, b = result.json()["items"]
        assert a["host"] == "aurora.localhost"
        assert b["host"] == "mare.localhost"
        for address, item in ((AURORA, a), (MARE, b)):
            with TestClient(app, base_url=address) as seller:
                assert seller.get(market, headers={"X-Forwarded-Host": central}).status_code == 404
                assert seller.get("/api/storefront").json()["name"] == item["store"]
                offer = seller.get("/api/shop", params={"q": "ORLA-27"}).json()["items"][0]
                assert item["product"] == offer
        after = visitor.get(market, params={"q": "ORLA-27", "after": "aurora.localhost/ORLA-27"})
        assert after.json() == {"items": [b], "next_after": None}
        assert (
            visitor.get(market, params={"after": "suspensa.localhost/ORLA-27"}).status_code == 422
        )
        assert visitor.get(market, params={"q": "abc\n"}).status_code == 422
        assert visitor.get(market, params={"q": "x" * 81}).status_code == 422
