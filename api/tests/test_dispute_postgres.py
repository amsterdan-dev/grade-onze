"""Redelivery cannot change the amount attached to a financial movement."""

import pytest
from fastapi.testclient import TestClient
from test_direct_orders_postgres import event, fill, orders, write
from test_settlements_postgres import balance, deliver

from marketplace.bootstrap.api import app
from marketplace.modules.platform.tests.test_stores_http import AURORA, login

pytestmark = pytest.mark.integration


def test_dispute_after_refund_cannot_corrupt_a_released_payout() -> None:
    with TestClient(app, base_url=AURORA) as client:
        headers = login(client)
        sale = client.post(orders, json=fill(client, headers), headers=write(headers))
        assert sale.status_code == 200
        order = sale.json()["id"]
        for action in ("issue", "capture", "dispute", "dispute", "release_dispute"):
            event(client, headers, order, action)
        deliver(client, headers, order)

        key = write(headers)
        discount = {"reason": "discount", "quantity": 0, "line_id": None, "amount_cents": 3000}
        path = f"{orders}/{order}"
        accepted = client.post(f"{path}/adjustments", json=discount, headers=key)
        assert accepted.status_code == 202
        event(client, headers, order, "refund", key["Idempotency-Key"])
        before = balance(client, headers, order)
        assert before["confirm_cents"] > 0
        assert [m["kind"] for m in before["movements"]].count("dispute") == 1
        for action in ("dispute", "release_dispute"):
            response = client.post(
                f"{path}/events",
                json={"action": action, "adjustment_id": None},
                headers=write(headers),
            )
            assert response.status_code == 409
        after = balance(client, headers, order)
        assert "movement_mismatch" not in after["issues"]
        assert after["movements"] == before["movements"]
        assert after["confirm_cents"] == before["confirm_cents"]
