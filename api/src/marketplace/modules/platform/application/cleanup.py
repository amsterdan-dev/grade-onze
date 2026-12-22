from collections.abc import Callable

from .tasks import Lease, StaleLease


def drain(
    claim: Callable[[], Lease | None],
    execute: Callable[[Lease], None],
    stopping: Callable[[], bool],
    limit: int = 100,
) -> None:
    for _ in range(limit):
        if stopping():
            return
        lease = claim()
        if lease is None:
            return
        try:
            execute(lease)
        except StaleLease:
            # A newer lease or an expired one can never be acknowledged here.
            continue
