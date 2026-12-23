from typing import Any, Protocol
from uuid import UUID

type User = tuple[str, str, str]
type Data = dict[str, Any]


class Service(Protocol):
    def read(self, user: User, campaign: UUID) -> tuple[Data, str]: ...
    def change(
        self, user: User, campaign: UUID, key: UUID, body: Data, tag: str | None
    ) -> Data: ...
