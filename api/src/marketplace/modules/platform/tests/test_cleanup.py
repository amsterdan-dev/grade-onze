from datetime import UTC, datetime
from threading import Event
from uuid import UUID

from hypothesis import given
from hypothesis import strategies as st

from marketplace.modules.platform.application.cleanup import drain
from marketplace.modules.platform.application.tasks import Lease
from marketplace.modules.platform.domain.store import Store


@given(st.integers(min_value=1), st.text(alphabet="ABCéç", min_size=1, max_size=80))
def test_rename_preserves_identity_and_advances_once(revision: int, name: str) -> None:
    store = Store(UUID(int=1), "Aurora", revision)
    result = store.rename(f" {name} ", store.tag)
    assert result == Store(store.id, name, revision + 1)
    assert result.tag != store.tag


def test_stop_before_claiming_another_store() -> None:
    stop = Event()
    claimed: list[Lease] = []

    def claim() -> Lease:
        lease = Lease(UUID(int=1), UUID(int=2), UUID(int=3), 1, datetime.now(UTC))
        claimed.append(lease)
        return lease

    def execute(lease: Lease) -> None:
        assert lease == claimed[0]
        stop.set()

    drain(claim, execute, stop.is_set)
    assert len(claimed) == 1
