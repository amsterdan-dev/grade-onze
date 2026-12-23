"""A purchase during the loss of a campaign in another shop. Isolated integration only."""

import os

from fastapi.testclient import TestClient
from test_direct_orders_postgres import event, fill, orders, write

from marketplace.bootstrap.api import app
from marketplace.modules.platform.tests.test_stores_http import MARE, login

if os.environ.get("ENVIRONMENT") != "test" or os.environ.get("DB_HOST", "db") != "db":
    raise SystemExit("Somente no ensaio interno")

with TestClient(app, base_url=MARE) as client:
    headers = login(client, MARE)
    terms = fill(client, headers)
    command = write(headers)
    result = client.post(orders, headers=command, json=terms)
    assert result.status_code == 200, "Pedido não criado"
    order = result.json()
    assert client.post(orders, headers=command, json=terms).json() == order
    ref = order["id"]
    assert event(client, headers, ref, "timeout")["status"] == "uncertain"
    assert event(client, headers, ref, "reconcile")["status"] == "pending"
    assert event(client, headers, ref, "capture")["status"] == "paid"
    assert event(client, headers, ref, "capture")["captured_cents"] == terms["total_cents"]
    print("Maré · venda sob falha do simulador conciliada, uma captura após repetição.")
