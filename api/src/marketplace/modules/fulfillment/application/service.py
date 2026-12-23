"""One locked decision, one event, no implicit retries or financial commands."""

import json
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Protocol
from uuid import UUID

from ..domain.shipping import Document, assemble, change, require

type User = tuple[str, str, str]


class Journal(Protocol):
    def snapshot(self) -> Document: ...
    def record(self, key: UUID, digest: str, event: Document, pieces: list[Document]) -> None: ...


class Fulfillment:
    def __init__(
        self, transaction: Callable[[User, str, UUID], AbstractContextManager[Journal]]
    ) -> None:
        self.transaction = transaction

    def read(self, user: User, kind: str, ref: UUID) -> Document:
        with self.transaction(user, kind, ref) as journal:
            board = assemble(journal.snapshot())
            if not board["editor"]:
                for entry in board["events"]:
                    entry.update(actor=None, cents=None, reason=None)
            return board

    def change(self, user: User, kind: str, ref: UUID, key: UUID, body: Document) -> Document:
        with self.transaction(user, kind, ref) as journal:
            board = assemble(journal.snapshot())
            digest = json.dumps(body, sort_keys=True, ensure_ascii=False)
            for event in board["events"]:
                if event["operation"] == str(key) and event["actor"] == board["actor"]:
                    require(event["digest"] == digest)
                    return dict(event) | {"replay": True}
            result = change(board, body)
            selected = [
                p
                for p in result["pieces"]
                if p["id"] in body["pieces"]
                or (body["action"] in ("exchange", "replace") and p["source"] in body["pieces"])
            ]
            receipt = body | {
                "revision": result["revision"],
                "shipment": result["shipment"],
                "pieces": [p["id"] for p in selected],
                "replay": False,
            }
            journal.record(key, digest, receipt, selected)
            return receipt
