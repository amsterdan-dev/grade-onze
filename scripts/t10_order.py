"""Probe the live API from the disposable development network used by t10.sh."""

import hashlib
import json
import os
import sys
from http.client import HTTPConnection
from uuid import uuid4

host = "aurora.localhost"
headers = {"Host": host, "Origin": f"http://{host}", "Content-Type": "application/json"}


def request(path, body=None, *, tag=None):
    method = "PATCH" if tag else "GET" if body is None else "POST"
    sent = headers.copy()
    if tag:
        sent["If-Match"] = tag
    if body is not None:
        sent["Idempotency-Key"] = str(uuid4())
    client = HTTPConnection("api", 8000, timeout=10)
    try:
        data = json.dumps(body) if body is not None else None
        client.request(method, f"/api/{path}", data, sent)
        reply = client.getresponse()
        if reply.status != 200:
            raise SystemExit(f"T10 · {method} {path} · HTTP {reply.status}")
        value = json.load(reply)
        if path == "session":
            headers["Cookie"] = reply.headers["Set-Cookie"].split(";")[0]
            headers["X-CSRF-Token"] = value["csrf"]
        return value, reply.headers.get("ETag")
    finally:
        client.close()


def create_order():
    _, previous = request("store")
    _, revised = request("store", {"name": "Orla Onze"}, tag=previous)
    assert previous and revised and revised != previous
    cart, _ = request("cart")
    page, _ = request("shop?q=ORLA-27")
    shirt = next(item for item in page["items"] if item["sku"] == "ORLA-27")
    added, _ = request(
        "cart",
        {
            "action": "add",
            "line_id": None,
            "selection": {
                "offer_id": shirt["offer_id"],
                "revision": shirt["revision"],
                "sku": "ORLA-27-AZ",
                "size": "M",
                "quantity": 1,
                "print": "LIA 10",
            },
            "delivery": None,
            "coupon": None,
            "intent": cart["intent"],
            "revision": cart["revision"],
        },
    )
    terms = {key: added[key] for key in ("intent", "revision", "total_cents")}
    order, _ = request("orders", terms | {"destination": None})
    for action in ("issue", "capture"):
        request(f"orders/{order['id']}/events", {"action": action, "adjustment_id": None})


if (
    os.getenv("ENVIRONMENT") != "development"
    or not os.getenv("T10_PROJECT", "").startswith("grade-t10-")
    or sys.argv[1:] not in (["create"], ["read"])
):
    raise SystemExit("Execute apenas por meio de scripts/t10.sh.")
request("session", {"email": "lia@example.test", "password": os.environ["DEMO_PASSWORD"]})
if sys.argv[1] == "create":
    create_order()
store, etag = request("store")
history, _ = request("orders")
(receipt,) = history["items"]
assert store == {"name": "Orla Onze", "revision": 2} and etag
assert receipt["host"] == host and receipt["reservation"] == "committed"
assert receipt["payment"]["status"] == "paid"
assert receipt["payment"]["captured_cents"] == receipt["total_cents"] > 0
assert receipt["lines"][0]["print"] == "LIA 10"
# Only compare the stable business records. No session data leaves this container.
snapshot = json.dumps([store, etag, receipt], sort_keys=True)
print(hashlib.sha256(snapshot.encode()).hexdigest())
