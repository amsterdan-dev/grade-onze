"""Reconcile movement references before combining the day's seller totals."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from .ledger import Balance, FinanceConflict, Reconciliation, positive


@dataclass(frozen=True, slots=True)
class Entry:
    store: UUID
    order: UUID
    id: UUID
    day: date
    kind: str
    cents: int

    def __post_init__(self) -> None:
        positive(self.cents)
        if self.kind not in {"capture", "excess", "refund", "excess_return", "dispute", "release"}:
            raise FinanceConflict


@dataclass(frozen=True, slots=True)
class Case:
    order: UUID
    reason: str
    owner: str = "financeiro"


@dataclass(frozen=True, slots=True)
class DailyReport:
    store: UUID
    day: date
    orders: int
    captured_cents: int
    refunded_cents: int
    commission_cents: int
    seller_cents: int
    cases: tuple[Case, ...]
    currency: str = "BRL"


type Entries = dict[UUID, dict[UUID, Entry]]


def _group(store: UUID, day: date, stream: Iterable[Entry]) -> Entries:
    result: Entries = defaultdict(dict)
    seen: dict[UUID, Entry] = {}
    for item in stream:
        if item.store != store or seen.setdefault(item.id, item) != item:
            raise FinanceConflict
        if item.day <= day:
            result[item.order][item.id] = item
    return result


def _balance(rows: Iterable[Entry]) -> Balance:
    totals: dict[str, int] = defaultdict(int)
    for item in rows:
        totals[item.kind] += item.cents
    return Balance(
        total=totals["capture"],
        captured=totals["capture"] + totals["excess"],
        refunded=totals["refund"] + totals["excess_return"],
        excess_refunded=totals["excess_return"],
        disputed=totals["dispute"] - totals["release"],
    )


def _opening(rows: Iterable[Entry], day: date) -> Balance:
    return _balance(item for item in rows if item.day < day)


def reconcile(
    store: UUID,
    day: date,
    ledger: Iterable[Entry],
    remote: Iterable[Entry],
    payouts: Mapping[UUID, int],
) -> DailyReport:
    """Payouts are signed deltas. A refund may reverse yesterday's commission."""
    actual, bank = _group(store, day, ledger), _group(store, day, remote)
    cases: list[Case] = []
    orders = captured = refunded = commission = seller = 0
    for order in sorted(actual.keys() | bank.keys() | payouts.keys()):
        local, external = actual.get(order, {}), bank.get(order, {})
        if not local:
            cases.append(Case(order, "missing_order"))
            continue
        if order not in payouts and not any(
            entry.day == day for entry in (*local.values(), *external.values())
        ):
            continue
        orders += 1
        opening = _opening(local.values(), day)
        closing = _balance(local.values())
        reported = _balance(external.values())
        payout = payouts.get(order)
        if payout is not None:
            payout += opening.seller
        issues = Reconciliation(closing, reported.captured, reported.refunded).reconcile(payout)
        cases.extend(Case(order, issue) for issue in issues)
        # Two references can diverge even when their amounts cancel out exactly.
        if local != external:
            cases.append(Case(order, "movement_mismatch"))
        if closing.excess:
            cases.append(Case(order, "excess"))
        if closing.disputed:
            cases.append(Case(order, "dispute"))
        captured += closing.captured - opening.captured
        refunded += closing.refunded - opening.refunded
        commission += closing.commission - opening.commission
        seller += closing.seller - opening.seller
    return DailyReport(store, day, orders, captured, refunded, commission, seller, tuple(cases))
