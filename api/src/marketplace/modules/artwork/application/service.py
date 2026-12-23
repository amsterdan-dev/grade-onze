from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from uuid import UUID

from ..domain.proofs import check_tag, decide, digest
from ..domain.proofs import tag as board_tag
from .port import Data, User


@dataclass(frozen=True)
class Studio:
    board: Data
    editor: bool
    captain: bool
    prior: Callable[[UUID, str], Data | None]
    save: Callable[[UUID, str, Data, Data], None]


class AccessDenied(Exception):
    pass


class Artwork:
    def __init__(
        self, session: Callable[[User, UUID, bool], AbstractContextManager[Studio]]
    ) -> None:
        self.session = session

    def read(self, user: User, campaign: UUID) -> tuple[Data, str]:
        with self.session(user, campaign, False) as studio:
            return studio.board, board_tag(studio.board)

    def change(self, user: User, campaign: UUID, key: UUID, body: Data, tag: str | None) -> Data:
        with self.session(user, campaign, True) as studio:
            publish = body["action"] == "publish"
            if not (studio.editor if publish else studio.captain):
                raise AccessDenied
            value = tag.strip(" \t") if tag is not None else None
            fingerprint = digest([str(campaign), body, value])
            prior = studio.prior(key, fingerprint)
            if prior is not None:
                return prior | {"replay": True}
            board = studio.board
            check_tag(value, board_tag(board))
            proofs = body["proofs"]
            affected = {p["group"] for p in proofs}
            for proof in board["proofs"]:
                if proof["group"] not in affected or not proof["author_is_captain"]:
                    continue
                if not publish or (studio.captain and body.get("sponsor") == proof["sponsor"]):
                    raise AccessDenied
            versions = decide(board, body)
            if publish:
                proofs = [
                    item | {"revision": versions[item["group"]]["revision"]} for item in proofs
                ]
            receipt = {
                "action": body["action"],
                "grid_revision": board["grid_revision"],
                "proofs": proofs,
                "replay": False,
            }
            studio.save(key, fingerprint, receipt, versions)
            return receipt
