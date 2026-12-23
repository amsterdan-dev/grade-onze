"""Paced local HTTP clients. Refuse arbitrary destinations or run lengths."""

import json
import os
import platform
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from http.cookies import SimpleCookie
from pathlib import Path
from statistics import fmean
from threading import Lock
from typing import Any
from uuid import uuid4

type Document = dict[str, Any]
STEP_SECONDS = 4


def buyers() -> list[tuple[int, int]]:
    return [(shop, slot) for slot in range(10) for shop in range(1, 11)]


def sku(shop: int, slot: int, step: int) -> str:
    return f"TEN-{shop:02}-{(step * 10 + slot) % 1000 + 1:04}"


def percentile(samples: list[float]) -> float:
    if not samples:
        raise ValueError("Sem amostra")
    return sorted(samples)[(95 * len(samples) - 1) // 100]


def within_targets(samples: dict[str, list[float]]) -> bool:
    return percentile(samples["catalog"]) <= 400 and percentile(samples["order"]) <= 900


def planned(seconds: int) -> list[int]:
    if seconds not in (45, 1800):
        raise ValueError("Janela não prevista")
    # The window is half open. One client starts every 40 ms.
    all_slots = seconds * 100 // STEP_SECONDS
    cycles, extra = divmod(all_slots, 100)
    return [cycles + int(i < extra) for i in range(100)]


def verify_slots(seconds: int, completed: list[int], total: int) -> None:
    expected = planned(seconds)
    if completed != expected:
        raise ValueError("Há sessão com quantidade incorreta de operações")
    if total != sum(expected):
        raise ValueError("Total HTTP incompatível com a janela")


def validate_traffic(seconds: int, observed: dict[str, int]) -> None:
    # Derive the exact expected distribution independently of the client's loop.
    expected: Counter[str] = Counter()
    for index, slots in enumerate(planned(seconds)):
        initial = index % 6 + 1
        cycles, tail = divmod(slots - initial - 4, 9)
        expected["catalog"] += initial + cycles * 6 + min(6, tail)
        for i, key in enumerate(("cart-read", "cart-add", "order"), start=7):
            expected[key] += 1 + cycles + int(tail >= i)
        expected["replay"] += 1
    if dict(expected) != observed:
        raise ValueError("A mistura não confere com a carga planejada")


def check_order(
    receipt: Document, host: str, intent: str, code: str, value: int, prior: str | None
) -> None:
    payment = receipt["payment"]
    if (
        receipt["host"] != host
        or receipt["intent"] != intent
        or not receipt["id"]
        or (prior and receipt["id"] != prior)
        or receipt["total_cents"] != value
        or payment["status"] != "queued"
        or payment["order_id"] != receipt["id"]
        or payment["total_cents"] != value
        or len(receipt["lines"]) != 1
        or receipt["lines"][0]["sku"] != code
        or receipt["lines"][0]["quantity"] != 1
    ):
        raise ValueError("pedido divergente")


class Meter:
    def __init__(self) -> None:
        self.lock = Lock()
        self.samples: dict[str, list[float]] = defaultdict(list)
        self.delays: list[float] = []
        self.errors: Counter[str] = Counter()
        self.orders: set[str] = set()
        self.codes: set[str] = set()

    def record(self, kind: str, ms: float, delay: float) -> None:
        with self.lock:
            self.samples[kind].append(ms)
            self.delays.append(delay)

    def failure(self, key: str) -> None:
        with self.lock:
            self.errors[key] += 1

    def report(self, elapsed: float) -> None:
        with self.lock:
            total = sum(map(len, self.samples.values()))
            print(
                f"{elapsed:.1f}s · {total} HTTP · {total / elapsed:.2f} req/s · "
                f"{len(self.orders)} pedidos · {len(self.codes)} SKUs · "
                f"erros {dict(self.errors)}"
            )
            if self.delays:
                print(
                    f"  atraso do gerador p95={percentile(self.delays):.2f}ms "
                    f"máx={max(self.delays):.2f}ms"
                )
            for kind, values in sorted(self.samples.items()):
                print(
                    f"  {kind}: {len(values)} ({len(values) * 100 / total:.2f}%) "
                    f"média={fmean(values):.2f}ms p95={percentile(values):.2f}ms "
                    f"máx={max(values):.2f}ms"
                )


class Client:
    def __init__(self, shop: int, slot: int, meter: Meter) -> None:
        self.host = f"carga{shop:02}.localhost"
        self.shop = shop
        self.slot = slot
        self.headers = {
            "Host": self.host,
            "Origin": "http://" + self.host,
            "Content-Type": "application/json",
        }
        self.http = HTTPConnection("api", 8000, timeout=10)
        self.meter = meter
        self.operation = "login"
        self.orders = 0
        self.completed = 0
        self.due = 0.0

    def request(
        self, kind: str, path: str, body: Document | None = None, key: str | None = None
    ) -> Document:
        self.operation = kind
        headers = self.headers.copy()
        if key:
            headers["Idempotency-Key"] = key
        payload = json.dumps(body) if body is not None else None
        delay = max(0.0, (time.monotonic() - self.due) * 1000)
        start = time.perf_counter()
        self.http.request("POST" if payload else "GET", "/api/" + path, payload, headers)
        response = self.http.getresponse()
        data = response.read()
        if kind != "login":
            self.meter.record(kind, (time.perf_counter() - start) * 1000, delay)
        if response.status != 200:
            self.operation = f"{kind}-HTTP-{response.status}"
            if response.status == 409:
                code = json.loads(data).get("code")
                if code in {
                    "finance_conflict",
                    "stock_conflict",
                    "order_conflict",
                    "cart_conflict",
                    "offer_changed",
                    "purchase_conflict",
                }:
                    self.operation += "-" + code
            raise ValueError("Falha HTTP")
        result: Document = json.loads(data)
        if kind == "login":
            cookie = SimpleCookie(response.getheader("Set-Cookie"))
            self.headers["Cookie"] = cookie["grade_dev"].OutputString(attrs=[])
            self.headers["X-CSRF-Token"] = result["csrf"]
        elif result.get("host") != self.host:
            raise ValueError("Loja divergente")
        return result

    def login(self) -> None:
        try:
            self.request(
                "login",
                "session",
                {"email": f"p{self.slot}@example.test", "password": os.environ["DEMO_PASSWORD"]},
            )
        except Exception as error:
            raise SystemExit(self.operation + "-" + type(error).__name__) from None
        finally:
            self.http.close()

    def catalog(self, step: int) -> Document:
        code = sku(self.shop, self.slot, step)
        serial = int(code[-4:])
        query = f"q={code}" if step % 2 else f"after={code[:-4]}{serial - 1:04}"
        result = self.request("catalog", "shop?" + query)
        items = result["items"]
        if (
            not items
            or items[0]["sku"] != code
            or items[0]["unit_cents"] != 10000 + serial
            or any(not row["sku"].startswith(code[:7]) for row in items)
        ):
            raise ValueError("Catálogo divergente")
        with self.meter.lock:
            self.meter.codes.add(code)
        offer: Document = items[0]
        return offer

    def run(self, start: float, duration: int, index: int) -> None:
        step = 0
        until_purchase = index % 6 + 1
        item: Document = {}
        cart: Document = {}
        body: Document = {}
        prior = None
        key = ""
        try:
            while (
                due := start + index * STEP_SECONDS / 100 + self.completed * STEP_SECONDS
            ) < start + duration:
                time.sleep(max(0, due - time.monotonic()))
                if self.meter.errors or time.monotonic() >= start + duration:
                    break
                self.due = due
                if until_purchase > 0:
                    item = self.catalog(step)
                    step += 1
                elif until_purchase == 0:
                    cart = self.request("cart-read", "cart")
                    if cart["lines"]:
                        raise ValueError("Carrinho divergente")
                elif until_purchase == -1:
                    cart = self.request(
                        "cart-add",
                        "cart",
                        {
                            "intent": cart["intent"],
                            "revision": cart["revision"],
                            "action": "add",
                            "selection": {
                                "offer_id": item["offer_id"],
                                "revision": item["revision"],
                                "sku": item["sku"] + "-AZ",
                                "size": "M",
                                "quantity": 1,
                                "print": None,
                            },
                            "line_id": None,
                            "delivery": None,
                            "coupon": None,
                        },
                        str(uuid4()),
                    )
                    body = {
                        "intent": cart["intent"],
                        "revision": cart["revision"],
                        "total_cents": item["unit_cents"],
                        "destination": None,
                    }
                    key = str(uuid4())
                    prior = None
                else:
                    kind = "replay" if prior else "order"
                    result = self.request(kind, "orders", body, key)
                    check_order(
                        result,
                        self.host,
                        body["intent"],
                        item["sku"] + "-AZ",
                        item["unit_cents"],
                        prior,
                    )
                    if not prior:
                        prior = result["id"]
                        self.orders += 1
                        with self.meter.lock:
                            if prior in self.meter.orders:
                                raise ValueError("Pedido duplicado")
                            self.meter.orders.add(prior)
                    if self.orders > 1 or kind == "replay":
                        until_purchase = 7
                until_purchase -= 1
                self.completed += 1
        except Exception as error:
            self.meter.failure(self.operation + "-" + type(error).__name__)
        finally:
            self.http.close()


def main(seconds: int) -> None:
    clients = []
    meter = Meter()
    for shop, slot in buyers():
        clients.append(Client(shop, slot, meter))
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(Client.login, clients))
    print(
        platform.machine(),
        platform.release(),
        os.cpu_count(),
        "CPUs visíveis",
        Path("/proc/meminfo").read_text().splitlines()[0],
        "Python",
        platform.python_version(),
    )
    model = next(
        (
            line
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        "CPU não identificada",
    )
    print(model)
    print("100 sessões autenticadas · 10 lojas · 10.000 SKUs · intervalo de 4 s")
    print(
        "INÍCIO",
        time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        seconds,
        "s · sem chamadas a provedores, tempo externo 0 ms",
    )
    start = time.monotonic() + 0.5
    with ThreadPoolExecutor(max_workers=100) as pool:
        tasks = [pool.submit(client.run, start, seconds, i) for i, client in enumerate(clients)]
        next_report = 60
        while time.monotonic() < start + seconds:
            time.sleep(1)
            if time.monotonic() >= start + next_report:
                meter.report(time.monotonic() - start)
                next_report += 60
            if meter.errors:
                break
        for task in tasks:
            task.result()
    meter.report(time.monotonic() - start)
    if (
        meter.errors
        or min(user.orders for user in clients) < 1
        or len(meter.samples["replay"]) != 100
        or (seconds == 1800 and len(meter.codes) != 10000)
    ):
        raise SystemExit("Falha na carga ou na cobertura das sessões")
    counts = {key: len(samples) for key, samples in meter.samples.items()}
    verify_slots(seconds, [client.completed for client in clients], sum(counts.values()))
    validate_traffic(seconds, counts)
    print("ALVOS", "OK" if within_targets(meter.samples) else "EXCEDIDOS")
    print("PEDIDOS", len(meter.orders))


if __name__ == "__main__":
    if (
        os.environ.get("GRADE_LOAD") != "isolated"
        or os.environ.get("ENVIRONMENT") != "test"
        or sys.argv[1:] not in (["45"], ["1800"])
    ):
        raise SystemExit("Somente o laboratório de carga")
    main(int(sys.argv[1]))
