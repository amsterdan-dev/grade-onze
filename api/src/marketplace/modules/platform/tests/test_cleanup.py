from threading import Event
from uuid import UUID

from hypothesis import given
from hypothesis import strategies as st

from marketplace.modules.platform.application.cleanup import clean_sessions
from marketplace.modules.platform.domain.store import Store


@given(st.integers(min_value=1), st.text(alphabet="ABCéç", min_size=1, max_size=80))
def test_rename_preserves_identity_and_advances_once(revision: int, name: str) -> None:
    store = Store(UUID(int=1), "Aurora", revision)
    result = store.rename(f" {name} ", store.tag)
    assert result == Store(store.id, name, revision + 1)
    assert result.tag != store.tag


def test_stop_before_claiming_another_store() -> None:
    stop = Event()
    seen: list[UUID] = []

    def delete_expired(store: UUID) -> None:
        seen.append(store)
        stop.set()

    clean_sessions([UUID(int=1), UUID(int=2)], delete_expired, stop.is_set)
    assert seen == [UUID(int=1)]
