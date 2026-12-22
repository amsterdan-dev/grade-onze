"""Read the local provider's signed deliveries independently from posted funds."""

from collections import defaultdict
from datetime import date
from uuid import UUID

from sqlalchemy import Connection, text

from ..domain.settlement import DailyReport, Entry, reconcile


def _provider_payouts(entries: list[Entry], day: date) -> dict[UUID, int]:
    # The local provider rounds the cumulative fee on ordinary sales, excluding
    # excess payments, and reverses its fee on the day of each partial refund.
    before: dict[UUID, int] = defaultdict(int)
    after: dict[UUID, int] = defaultdict(int)
    active: set[UUID] = set()

    def transfer(cents: int) -> int:
        return cents - (cents * 5 + 50) // 100

    for entry in entries:
        if entry.day == day:
            active.add(entry.order)
        if entry.kind in {"capture", "refund"}:
            value = entry.cents if entry.kind == "capture" else -entry.cents
            after[entry.order] += value
            if entry.day < day:
                before[entry.order] += value
    return {order: transfer(after[order]) - transfer(before[order]) for order in active}


def daily_report(db: Connection, store_id: UUID, day: date) -> DailyReport:
    """Use a dedicated, read-only transaction owned by the operator command."""
    db.execute(text("SELECT set_config('app.store_id',:shop,true)"), {"shop": str(store_id)})
    rows = db.execute(
        text("SELECT * FROM payment_reconciliation(:shop,:day)"),
        {"shop": store_id, "day": day},
    )
    ledger: list[Entry] = []
    bank: list[Entry] = []
    for row in rows:
        stream = ledger if row.source == "ledger" else bank
        stream.append(Entry(store_id, row.receipt, row.reference, row.day_utc, row.kind, row.cents))
    return reconcile(store_id, day, ledger, bank, _provider_payouts(bank, day))
