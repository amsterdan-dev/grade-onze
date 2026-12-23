"""Private OpenTelemetry provider. Only an allowlist of values can reach stdout."""

import json
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from hashlib import sha256
from time import perf_counter_ns
from typing import Literal
from uuid import UUID

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import StatusCode

type Operation = Literal["checkout", "catalog", "provider", "notice", "task", "dispatcher", "other"]
type Outcome = Literal["ok", "refused", "failed", "held"]


def journey(method: str, path: str) -> Operation:
    if method == "GET" and path in {"/api/shop", "/api/catalog", "/api/collection"}:
        return "catalog"
    if method == "POST" and path == "/api/orders":
        return "checkout"
    return "other"


def classify(code: int) -> Outcome:
    if code >= 500 or code in (408, 429):
        return "failed"
    return "refused" if code >= 400 else "ok"


@dataclass(slots=True)
class Observation:
    result: Outcome = "ok"


class Signals:
    def __init__(self, emit: Callable[[str], None] | None) -> None:
        self.emit = emit
        self.tracer = TracerProvider().get_tracer("grade-onze")

    def send(self, event: dict[str, object]) -> None:
        if self.emit:
            # A lost diagnostic must never change the outcome of a sale.
            with suppress(OSError):
                self.emit(json.dumps(event, separators=(",", ":")))

    @contextmanager
    def attempt(
        self, operation: Operation, *, reference: UUID | None = None
    ) -> Iterator[Observation]:
        sample = Observation()
        start = perf_counter_ns()
        with self.tracer.start_as_current_span(
            operation, record_exception=False, set_status_on_exception=False
        ) as span:
            try:
                yield sample
            except BaseException:
                sample.result = "failed"
                raise
            finally:
                elapsed = (perf_counter_ns() - start) / 1_000_000
                span.set_attribute("grade.outcome", sample.result)
                if sample.result == "failed":
                    span.set_status(StatusCode.ERROR)
                context = span.get_span_context()
                parent = getattr(span, "parent", None)
                data: dict[str, object] = {
                    "signal": "grade.attempt",
                    "trace": f"{context.trace_id:032x}",
                    "span": f"{context.span_id:016x}",
                    "parent": f"{parent.span_id:016x}" if parent else None,
                    "operation": operation,
                    "outcome": sample.result,
                    "elapsed_ms": round(elapsed, 3),
                }
                if reference:
                    data["ref"] = sha256(reference.bytes).hexdigest()[:24]
                self.send(data)


signals = Signals(print if os.getenv("GRADE_SIGNALS") == "stdout" else None)
