"""In-process rehearsal only. This adapter never opens a network connection."""

import hmac
import json
from typing import get_args
from uuid import UUID, uuid5

from marketplace.observability import signals

from ..application.finance import Notice, Signed
from ..domain.ledger import FinanceConflict, Simulation, positive


class Simulator:
    def __init__(self, key: bytes) -> None:
        self._key = key

    def delivery(
        self, account: UUID, attempt: UUID, action: Simulation, amount: int, event_id: UUID
    ) -> Signed:
        with signals.attempt("provider", reference=attempt) as signal:
            if action in {"timeout", "refund_timeout", "fail_refund"}:
                signal.result = "failed"
            return self._deliver(account, attempt, action, amount, event_id)

    def _deliver(
        self, account: UUID, attempt: UUID, action: Simulation, amount: int, event_id: UUID
    ) -> Signed:
        # Re-delivery can change the event ID, never the provider movement.
        # Refund confirmation and reconciliation refer to the same transfer.
        operation = "refund" if action in {"refund_timeout", "reconcile"} else action
        movement = uuid5(attempt, str(account) + "/" + operation)
        raw = json.dumps(
            [
                "sandbox",
                "grade",
                str(account),
                str(attempt),
                action,
                amount,
                str(event_id),
                str(movement),
                "BRL",
            ],
            separators=(",", ":"),
        ).encode()
        return raw, hmac.digest(self._key, raw, "sha256")

    def verify(self, packet: Signed) -> Notice:
        raw, signature = packet
        if not hmac.compare_digest(hmac.digest(self._key, raw, "sha256"), signature):
            raise FinanceConflict
        try:
            env, provider, account, attempt, action, amount, event, movement, currency = json.loads(
                raw
            )
            if (env, provider, currency) != ("sandbox", "grade", "BRL"):
                raise FinanceConflict
            if action not in get_args(Simulation.__value__):
                raise FinanceConflict
            positive(amount)
            return Notice(UUID(account), UUID(attempt), action, amount, UUID(event), UUID(movement))
        except (AttributeError, ValueError, TypeError) as error:
            raise FinanceConflict from error
