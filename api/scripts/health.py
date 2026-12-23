"""Bounded local signals. No customer routes, raw messages or arbitrary targets in the report."""

import json
import re
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from http.client import HTTPConnection, HTTPException
from math import isfinite

ALERTS = {
    "medicao": "Operação · leitura interrompida. Confira a conexão e o acesso do despachante.",
    "recusas": "Produto · concentração de recusas. Confira regras e lojas habilitadas.",
    "avisos": "Financeiro · aviso lento ou não aplicado. Reconciliar antes de repetir.",
    "divergencia": "Financeiro · pagamento incerto ou retido. Confira o razão e o provedor.",
    "fila": "Operação · sem pulso da fila em dois minutos. Verifique o trabalhador.",
    "atraso": "Operação · tarefas vencidas há mais de 120 s. Confira o banco e a fila.",
    "retidas": "Suporte · há trabalho retido. Confira o motivo antes de liberar.",
    "esgotadas": "Operação · tentativas esgotadas. Confira o efeito antes de repetir.",
    "compra": "Produto · menos de 99,9% de sucesso. Confira a jornada e suspenda a promoção.",
    "pedido": "API · p95 do pedido acima de 900 ms. Confira bloqueios e conexões.",
    "catalogo": "API · p95 do catálogo acima de 400 ms. Compare o plano da consulta.",
    "provedor": "Financeiro · falha do simulador. Concilie antes de reenviar.",
}


def dashboard(lines: Iterable[str]) -> tuple[str, list[str]]:
    ages: list[int] = []
    series: dict[str, list[float]] = {"catalog": [], "checkout": [], "provider": [], "notice": []}
    counts: Counter[str] = Counter()
    alarms: list[str] = []
    for raw in lines:
        if len(raw) > 1024:
            continue
        try:
            event = json.loads(raw)
        except RecursionError, ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("signal") == "grade.queue.error":
            if "medicao" not in alarms:
                alarms.append("medicao")
            continue
        if event.get("signal") == "grade.finance":
            issues = [event.get(k) for k in ("held", "uncertain")]
            if any(type(n) is int and n > 0 for n in issues) and "divergencia" not in alarms:
                alarms.append("divergencia")
            continue
        if event.get("signal") == "grade.queue":
            current = [event.get(k) for k in ("age_seconds", "held", "exhausted")]
            if all(type(n) is int and n >= 0 for n in current):
                ages = [int(n) for n in current if n is not None]
            continue
        if event.get("signal") != "grade.attempt":
            continue
        op, result, ms = event.get("operation"), event.get("outcome"), event.get("elapsed_ms")
        if not isinstance(op, str) or op not in series or result not in ("ok", "refused", "failed"):
            continue
        if (
            not isinstance(ms, (float, int))
            or isinstance(ms, bool)
            or not 0 <= ms <= 86_400_000
            or not isfinite(ms)
        ):
            continue
        counts[op + "." + result] += 1
        if result != "refused":
            series[op].append(ms)
    rows = []
    if not ages:
        alarms.append("fila")
    else:
        age, held, exhausted = ages
        rows.append(f"Fila · atraso {age} s · retidas {held} · esgotadas {exhausted}")
        if age > 120:
            alarms.append("atraso")
        if held:
            alarms.append("retidas")
        if exhausted:
            alarms.append("esgotadas")
    success = counts["checkout.ok"]
    total = success + counts["checkout.failed"]
    fraction = f"{success}/{total} · {100 * success / total:.3f}%" if total else "sem amostra"
    rows.append(f"Compra · {fraction} · recusas {counts['checkout.refused']}")
    if total and success * 1000 < total * 999:
        alarms.append("compra")
    for key, label, limit in (("catalog", "catalogo", 400), ("checkout", "pedido", 900)):
        group = series[key]
        if group:
            p95 = sorted(group)[(95 * len(group) - 1) // 100]
            rows.append(f"{label} · p95 {p95:.1f} ms · {len(group)} respostas")
            if p95 > limit:
                alarms.append(label)
    refused = counts["checkout.refused"]
    if refused >= 10 and refused >= total:
        alarms.append("recusas")
    notices = series["notice"]
    timely = sum(value <= 120000 for value in notices)
    if counts["notice.failed"] or timely * 100 < len(notices) * 99:
        alarms.append("avisos")
    if counts["provider.failed"]:
        alarms.append("provedor")
    return "\n".join(rows), alarms


type Check = Callable[[str, int, str, str], tuple[int, bytes]]


def get(target: str, port: int, path: str, host: str) -> tuple[int, bytes]:
    conn = HTTPConnection(target, port, timeout=5)
    try:
        conn.request("GET", path, headers={"Host": host})
        response = conn.getresponse()
        return response.status, response.read(2**20) if target == "web" else b""
    finally:
        conn.close()


def probe(check: Check = get) -> Iterator[tuple[str, bool]]:
    for name, target, port, path, host in (
        ("api", "api", 8000, "/ready", "aurora.localhost"),
        ("aurora", "web", 5173, "/", "aurora.localhost"),
        ("mare", "web", 5173, "/", "mare.localhost"),
    ):
        try:
            status, body = check(target, port, path, host)
            ok = status == 200
            if target == "web":
                store = re.search(rb'<main\b[^>]*\sdata-store="([^"]+)"', body)
                ok = ok and store is not None and store[1] == host.encode()
        except OSError, HTTPException:
            ok = False
        yield name, ok


def readiness(attempts: int, check: Check = get) -> int:
    for attempt in range(1, attempts + 1):
        if attempt > 1:
            time.sleep(1)
        failed = False
        for name, ok in probe(check):
            print(f"{attempt} · {name}", "disponível" if ok else "indisponível", flush=True)
            failed |= not ok
        if not failed:
            return 0
    return 1


def main() -> int:
    if sys.argv[1:] == ["probe"]:
        return readiness(1)
    if sys.argv[1:] == ["wait"]:
        return readiness(60)
    if sys.argv[1:] != ["report"]:
        return 2
    body, alarms = dashboard(sys.stdin)
    print(body)
    for alarm in alarms:
        print("Alerta ·", ALERTS[alarm])
    return int(bool(alarms))


if __name__ == "__main__":
    raise SystemExit(main())
