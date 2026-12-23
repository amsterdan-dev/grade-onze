from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from load_http import (
        buyers,
        check_order,
        percentile,
        sku,
        validate_traffic,
        verify_slots,
        within_targets,
    )
else:
    from scripts.load_http import (
        buyers,
        check_order,
        percentile,
        sku,
        validate_traffic,
        verify_slots,
        within_targets,
    )


def test_catalog_routes_all_ten_stores_and_each_sku_once_per_pass() -> None:
    audience = buyers()
    assert len(audience) == len(set(audience)) == 100
    touched = {sku(shop, slot, step) for shop, slot in audience for step in range(100)}
    assert len(touched) == 10000
    assert all(sku(shop, slot, 100) == sku(shop, slot, 0) for shop, slot in audience)


def test_p95_by_nearest_rank_and_no_empty_result() -> None:
    assert percentile([1000, *range(19)]) == 18
    assert percentile([1, 3, 2]) == 3
    with pytest.raises(ValueError, match="amostra"):
        percentile([])


def test_replay_requires_same_store_intent_and_id() -> None:
    receipt = {
        "host": "carga01.localhost",
        "intent": "A",
        "id": "B",
        "total_cents": 1000,
        "lines": [{"sku": "TEN-01-AZ", "quantity": 1}],
        "payment": {"order_id": "B", "total_cents": 1000, "status": "queued"},
    }
    check_order(receipt, "carga01.localhost", "A", "TEN-01-AZ", 1000, "B")
    for delta in (
        {"host": "carga02.localhost"},
        {"intent": "C"},
        {"id": "D"},
        {"total_cents": 2000},
    ):
        with pytest.raises(ValueError, match="pedido"):
            check_order(receipt | delta, "carga01.localhost", "A", "TEN-01-AZ", 1000, "B")


def test_catalog_and_order_targets_are_independent_and_exclude_replays() -> None:
    samples = {"catalog": [400.0], "order": [900.0], "replay": [9100.0]}
    assert within_targets(samples)
    assert not within_targets(samples | {"catalog": [400.01]})
    assert not within_targets(samples | {"order": [900.01]})


@pytest.mark.parametrize(
    ("seconds", "clients", "total"), [(45, [12] * 25 + [11] * 75, 1125), (1800, [450] * 100, 45000)]
)
def test_full_duration_and_completion_for_every_session(
    seconds: int, clients: list[int], total: int
) -> None:
    verify_slots(seconds, clients, total)
    with pytest.raises(ValueError, match="HTTP"):
        verify_slots(seconds, clients, total - 1)
    with pytest.raises(ValueError, match="sessão"):
        verify_slots(seconds, clients[:-1], total)
    # One slow client's last slot must not be masked by another client's extra call.
    clients[0] -= 1
    clients[-1] += 1
    with pytest.raises(ValueError, match="sessão"):
        verify_slots(seconds, clients, total)


def test_reconcile_log_with_the_scheduled_mix() -> None:
    pilot = {"catalog": 720, "cart-read": 105, "cart-add": 100, "order": 100, "replay": 100}
    full = {"catalog": 29916, "cart-read": 5000, "cart-add": 5000, "order": 4984, "replay": 100}
    validate_traffic(45, pilot)
    validate_traffic(1800, full)
    with pytest.raises(ValueError, match="mistura"):
        validate_traffic(1800, full | {"order": 4983, "catalog": 29917})
    with pytest.raises(ValueError, match="mistura"):
        validate_traffic(45, pilot | {"catalog": 719})
