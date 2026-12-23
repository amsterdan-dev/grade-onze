import json
from collections.abc import Iterator
from math import nan
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from health import dashboard, probe, readiness
else:
    from scripts.health import dashboard, probe, readiness


def sale(result: str, elapsed: float = 899) -> str:
    return json.dumps(
        {
            "signal": "grade.attempt",
            "operation": "checkout",
            "outcome": result,
            "elapsed_ms": elapsed,
        }
    )


def queue(age: int, held: int = 0, exhausted: int = 0) -> str:
    return json.dumps(
        {"signal": "grade.queue", "age_seconds": age, "held": held, "exhausted": exhausted}
    )


def test_one_in_a_thousand_and_latency_boundary_are_inclusive() -> None:
    rows = [sale("ok", 900)] * 999 + [sale("failed"), sale("refused"), queue(120)]
    text, alarms = dashboard(rows)
    assert not alarms
    assert "999/1000" in text
    assert "99.900%" in text
    assert "recusas 1" in text
    _, alarms = dashboard([*rows, sale("failed")])
    assert "compra" in alarms


def test_oldest_queue_and_exhaustion_require_action_without_log_leaks() -> None:
    rows = [
        "internal-private",
        "[]",
        "{}",
        "false",
        sale("malicious"),
        sale("ok", nan),
        sale("failed", -1),
        sale("ok", 902),
        queue(121, 3, 1),
        json.dumps(
            {
                "signal": "grade.attempt",
                "operation": "provider",
                "outcome": "failed",
                "elapsed_ms": 230,
            }
        ),
    ]
    text, alarms = dashboard(rows)
    assert set(alarms) == {"atraso", "retidas", "esgotadas", "provedor", "pedido"}
    assert "private" not in text
    assert "1/1" in text
    assert "nan" not in text


def test_no_samples_are_unknown_and_queue_requires_a_fresh_heartbeat() -> None:
    text, alarms = dashboard([])
    assert "sem amostra" in text
    assert "fila" in alarms
    assert "compra" not in alarms
    _, alarms = dashboard([queue(999), queue(1)])
    assert not alarms


@pytest.mark.parametrize("fail", [False, True])
def test_external_probe_checks_both_channels_even_when_the_first_fails(fail: bool) -> None:
    def service(target: str, port: int, path: str, host: str) -> tuple[int, bytes]:
        attempted.append((target, port, path, host))
        if fail and target == "api":
            raise TimeoutError
        return 200, f'<main data-store="{host}">Novo nome</main>'.encode()

    attempted: list[tuple[str, int, str, str]] = []
    checks: Iterator[tuple[str, bool]] = probe(service)
    assert dict(checks) == {"api": not fail, "aurora": True, "mare": True}
    assert len(attempted) == 3
    assert attempted[1][3] == "aurora.localhost"


@pytest.mark.parametrize("recovers", [False, True])
def test_startup_checks_store_identity_and_keeps_first_failure(
    recovers: bool, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    attempts: list[str] = []
    monkeypatch.setattr("time.sleep", lambda _: None)

    def service(target: str, port: int, path: str, host: str) -> tuple[int, bytes]:
        if target == "api":
            return 200, b""
        attempts.append(host)
        if len(attempts) <= 2 or not recovers:
            return 200, b'<main data-store="aurora.localhost">Mare</main>'
        return 200, f'<main data-store="{host}">Outra marca</main>'.encode()

    assert readiness(2, service) == int(not recovers)
    assert attempts == ["aurora.localhost", "mare.localhost"] * 2
    lines = capsys.readouterr().out.splitlines()
    assert "1 · mare indisponível" in lines
    assert ("2 · mare disponível" in lines) is recovers


def test_http_success_with_no_store_is_not_a_ready_storefront() -> None:
    def service(target: str, port: int, path: str, host: str) -> tuple[int, bytes]:
        return 200, b"<main>aurora.localhost mare.localhost</main>"

    assert dict(probe(service)) == {"api": True, "aurora": False, "mare": False}


def test_unexpected_concentration_of_refusals_is_not_green() -> None:
    _, alarms = dashboard([sale("refused")] * 100 + [queue(0)])
    assert "recusas" in alarms


def test_uncertain_finance_and_monitor_failure_trigger_separate_alarms() -> None:
    _, alarms = dashboard(
        [
            queue(0),
            json.dumps({"signal": "grade.queue.error"}),
            json.dumps({"signal": "grade.finance", "uncertain": 1, "held": 0}),
            json.dumps(
                {
                    "signal": "grade.attempt",
                    "operation": "notice",
                    "outcome": "ok",
                    "elapsed_ms": 120001,
                }
            ),
        ]
    )
    assert {"divergencia", "avisos", "medicao"} <= set(alarms)
