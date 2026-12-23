"""Operational signals must survive malicious paths and untrusted exception messages."""

import json
from uuid import uuid4

import pytest

from marketplace.observability import Signals, classify, journey


def test_only_bounded_operations_and_outcomes_can_be_reported() -> None:
    assert journey("POST", "/api/orders") == "checkout"
    assert journey("GET", "/api/shop") == "catalog"
    assert journey("GET", "/api/orders/customer-private") == "other"
    assert journey("PUT", "/api/orders") == "other"
    assert classify(200) == "ok"
    assert classify(409) == "refused"
    assert classify(422) == "refused"
    assert classify(429) == "failed"
    assert classify(503) == "failed"


def test_nested_spans_do_not_export_body_tracebacks_or_untrusted_fields() -> None:
    records: list[str] = []
    signals = Signals(records.append)
    with (
        pytest.raises(ValueError, match="private"),
        signals.attempt("checkout"),
        signals.attempt("provider"),
    ):
        raise ValueError("private")
    assert len(records) == 2
    child, parent = map(json.loads, records)
    assert child["trace"] == parent["trace"]
    assert child["parent"] == parent["span"]
    assert child["operation"] == "provider"
    assert parent["outcome"] == "failed"
    assert child["elapsed_ms"] >= 0
    assert "private" not in "".join(records)
    assert "exception" not in "".join(records)


def test_task_correlation_is_only_in_spans_and_signal_failure_cannot_block_sales() -> None:
    refs: list[str] = []
    task = uuid4()
    signals = Signals(refs.append)
    for _ in range(2):
        with signals.attempt("task", reference=task) as outcome:
            outcome.result = "held"
    assert len(refs) == 2
    first, retry = map(json.loads, refs)
    assert str(task) not in "".join(refs)
    assert first["ref"] == retry["ref"]
    assert first["span"] != retry["span"]
    assert retry["outcome"] == "held"

    def offline(_: str) -> None:
        raise OSError("unavailable")

    with Signals(offline).attempt("checkout"):
        pass


def test_timeout_still_returns_the_ambiguous_notice_and_raises_an_alarm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from marketplace.modules.payments.infrastructure import simulator

    records: list[str] = []
    monkeypatch.setattr(simulator, "signals", Signals(records.append))
    bank = simulator.Simulator(uuid4().bytes)
    ref = uuid4()
    from marketplace.modules.payments.public import Simulation

    commands: tuple[Simulation, ...] = ("timeout", "reconcile")
    for command in commands:
        packet = bank.delivery(uuid4(), ref, command, 100, uuid4())
        assert bank.verify(packet).action == command
    timeout, reconciliation = map(json.loads, records)
    assert timeout["outcome"] == "failed"
    assert reconciliation["outcome"] == "ok"
    assert timeout["ref"] == reconciliation["ref"]
    assert str(ref) not in "".join(records)


def test_failed_observation_does_not_take_down_scheduling(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import Mock

    from sqlalchemy import Engine
    from sqlalchemy.exc import SQLAlchemyError

    from marketplace.modules.platform.infrastructure import cleanup

    records: list[str] = []
    monkeypatch.setattr(cleanup, "signals", Signals(records.append))
    engine = Mock(spec=Engine)
    engine.begin.side_effect = SQLAlchemyError("private")
    dispatcher = cleanup.Dispatcher(engine)
    dispatcher.health()
    assert json.loads(records[0]) == {"signal": "grade.queue.error"}
    with pytest.raises(SQLAlchemyError, match="private"):
        dispatcher.schedule()
