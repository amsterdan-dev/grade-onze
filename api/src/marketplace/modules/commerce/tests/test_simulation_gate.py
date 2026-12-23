"""The closed storefront must never forward an event to the laboratory bank."""

from unittest.mock import create_autospec
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from marketplace.modules.commerce.application.orders import DirectSales
from marketplace.modules.commerce.presentation.orders import install_orders
from marketplace.modules.commerce.presentation.purchases import PurchasesClosed


def test_disabled_simulation_stops_before_dispatch() -> None:
    app = FastAPI()
    sales = create_autospec(DirectSales, instance=True)
    install_orders(
        app,
        sales,
        enabled=False,
        cookie="session",
        host=lambda _: "aurora.localhost",
        mutation_host=lambda _: "aurora.localhost",
        problem=BaseModel,
    )
    with TestClient(app) as client, pytest.raises(PurchasesClosed):
        client.post(
            f"/api/orders/{uuid4()}/events",
            headers={"X-CSRF-Token": "local", "Idempotency-Key": str(uuid4())},
            json={"action": "capture", "adjustment_id": None},
        )
    sales.event.assert_not_called()
