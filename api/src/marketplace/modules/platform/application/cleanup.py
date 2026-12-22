from collections.abc import Callable, Iterable
from uuid import UUID


def clean_sessions(
    stores: Iterable[UUID], delete_expired: Callable[[UUID], None], stopping: Callable[[], bool]
) -> None:
    for store in stores:
        if stopping():
            return
        delete_expired(store)
