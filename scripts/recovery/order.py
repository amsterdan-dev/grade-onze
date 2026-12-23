"""T11. Exercise the immutable tuple of order, attempt and line through a real API."""

import json
import os
import sys
from http.client import HTTPConnection
from typing import Any
from uuid import uuid4

type Document = dict[str, Any]
host = "aurora.localhost"
headers = {"Host": host, "Origin": "http://" + host, "Content-Type": "application/json"}


def require(result: object, stage: str) -> None:
    if not result:
        raise SystemExit("T11 · Divergência em " + stage)


def request(path: str, body: Document | None = None, key: str = "") -> Document:
    method = "GET" if body is None else "POST"
    sent = headers.copy()
    if body is not None:
        sent["Idempotency-Key"] = key or str(uuid4())
    connection = HTTPConnection("destination", 8000, timeout=15)
    try:
        payload = json.dumps(body) if body is not None else None
        connection.request(method, "/api/" + path, payload, sent)
        response = connection.getresponse()
        require(response.status == 200, f"{method} {path.split('/')[0]} HTTP {response.status}")
        result: Document = json.load(response)
        if path == "session":
            headers["Cookie"] = response.headers["Set-Cookie"].split(";")[0]
            headers["X-CSRF-Token"] = result["csrf"]
        return result
    finally:
        connection.close()


def inspect_contract() -> None:
    # The incompatible image is inspected offline. No database credentials or session.
    from marketplace.bootstrap.api import app

    paths = app.openapi()["paths"]
    required = {
        ("/api/orders", "get"): "readOrders",
        ("/api/orders", "post"): "confirmOrder",
        ("/api/orders/{order_id}/events", "post"): "simulatePayment",
    }
    for (path, method), operation in required.items():
        if paths.get(path, {}).get(method, {}).get("operationId") != operation:
            raise SystemExit(42)


def create() -> None:
    cart = request("cart")
    (shirt,) = [p for p in request("shop?q=ORLA-27")["items"] if p["sku"] == "ORLA-27"]
    updated = request(
        "cart",
        {
            "intent": cart["intent"],
            "revision": cart["revision"],
            "action": "add",
            "line_id": None,
            "selection": {
                "offer_id": shirt["offer_id"],
                "revision": shirt["revision"],
                "sku": "ORLA-27-AZ",
                "size": "M",
                "quantity": 1,
                "print": "TURMA 11",
            },
            "delivery": None,
            "coupon": None,
        },
    )
    review = {name: updated[name] for name in ("intent", "revision", "total_cents")}
    sale = request("orders", review | {"destination": None})
    require(sale["payment"]["status"] == "queued", "primeira escrita de B")


def complete() -> None:
    (sale,) = request("orders")["items"]
    (line,) = sale["lines"]
    require(line["print"] == "TURMA 11" and sale["reservation"] == "reserved", "reserva")
    pending = sale["payment"]
    require(pending["status"] == "queued" and pending["total_cents"] == 14990, "leitura")
    endpoint = "orders/" + sale["id"] + "/events"
    for verb, status in (("issue", "pending"), ("capture", "paid")):
        key = str(uuid4())
        body = {"action": verb, "adjustment_id": None}
        receipt = request(endpoint, body, key)
        require(request(endpoint, body, key) == receipt, "repetição do comando HTTP")
        payment = receipt["payment"]
        require(payment["attempt_id"] == pending["attempt_id"], "tentativa")
        require(payment["status"] == status, "transição")
    # A second event ID for the same provider movement exercises another deduplication layer.
    repeated = request(endpoint, {"action": "capture", "adjustment_id": None})
    require(repeated["payment"]["captured_cents"] == 14990, "captura repetida")
    (current,) = request("orders")["items"]
    require(current["reservation"] == "committed" and current["id"] == sale["id"], "estoque")
    (review,) = request("orders?scope=store")["items"]
    balance = review["payment"]
    require(balance["commission_cents"] == 750 and balance["seller_cents"] == 14240, "repartição")
    require(not balance["adjustments"] and balance["excess_cents"] == 0, "ajustes")


def main() -> None:
    require(os.getenv("T11_PROJECT", "").startswith("grade-t11-"), "isolamento")
    (action,) = sys.argv[1:]
    if action == "contract":
        inspect_contract()
        return
    request("session", {"email": "lia@example.test", "password": os.environ["DEMO_PASSWORD"]})
    if action == "empty":
        require(request("orders")["items"] == [], "pedido preexistente")
    elif action == "create":
        create()
    elif action == "complete":
        complete()
    else:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
