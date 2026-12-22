from uuid import uuid4

import pytest

from ..domain.ledger import FinanceConflict
from ..infrastructure.simulator import Simulator


def test_same_movement_across_new_events_but_a_real_excess_has_its_own_id() -> None:
    bank = Simulator(b"a" * 32)
    account, attempt = uuid4(), uuid4()
    first = bank.delivery(account, attempt, "capture", 10_000, uuid4())
    second = bank.delivery(account, attempt, "capture", 10_000, uuid4())
    excess = bank.delivery(account, attempt, "excess", 10_000, uuid4())
    notice = bank.verify(first)
    assert notice.event_id != bank.verify(second).event_id
    assert notice.movement_id == bank.verify(second).movement_id
    assert notice.movement_id != bank.verify(excess).movement_id


def test_an_untrusted_signature_or_mutated_amount_cannot_be_processed() -> None:
    bank = Simulator(b"a" * 32)
    untrusted = Simulator(b"b" * 32)
    delivery = bank.delivery(uuid4(), uuid4(), "capture", 10_000, uuid4())
    with pytest.raises(FinanceConflict):
        untrusted.verify(delivery)
    body, signature = delivery
    with pytest.raises(FinanceConflict):
        bank.verify((body.replace(b"10000", b"90000"), signature))
