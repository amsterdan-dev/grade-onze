from dataclasses import replace
from uuid import UUID, uuid4

import pytest

from marketplace.modules.platform.application.stores import (
    AccessDenied,
    Edit,
    KeyConflict,
    Receipt,
    Session,
    edit_store,
)
from marketplace.modules.platform.domain.store import InvalidName, Outdated, Store


class Ledger:
    def __init__(self) -> None:
        self.store = Store(uuid4(), "Aurora", 1)
        self.can_edit = True
        self.author = uuid4()
        self.writes: list[Receipt] = []

    def session(self, token: str) -> Session:
        return Session(self.author, "csrf", self.can_edit)

    def lock(self) -> Store:
        return self.store

    def find(self, author: UUID, key: UUID) -> Receipt | None:
        return next((r for r in self.writes if r.key == key and r.author == author), None)

    def save(self, receipt: Receipt) -> None:
        self.store = receipt.result
        self.writes.append(receipt)


def test_owner_renames_store_once_and_recovers_after_response_loss() -> None:
    ledger = Ledger()
    first = Edit(uuid4(), ledger.store.tag, "  Aurora FC  ")
    saved = edit_store(ledger, first, "token", "csrf")
    assert saved == Store(ledger.store.id, "Aurora FC", 2)
    next_edit = Edit(uuid4(), saved.tag, "Aurora Orla")
    latest = edit_store(ledger, next_edit, "token", "csrf")
    assert edit_store(ledger, first, "token", "csrf") == saved
    assert ledger.store == latest
    assert len(ledger.writes) == 2


def test_permission_checked_even_before_replaying_success() -> None:
    ledger = Ledger()
    command = Edit(uuid4(), ledger.store.tag, "Aurora FC")
    edit_store(ledger, command, "token", "csrf")
    ledger.can_edit = False
    with pytest.raises(AccessDenied):
        edit_store(ledger, command, "token", "csrf")
    assert len(ledger.writes) == 1


def test_reusing_intention_and_submitting_old_revision_are_distinct() -> None:
    ledger = Ledger()
    command = Edit(uuid4(), ledger.store.tag, "Aurora FC")
    current = edit_store(ledger, command, "token", "csrf")
    with pytest.raises(KeyConflict):
        edit_store(ledger, replace(command, tag=current.tag), "token", "csrf")
    with pytest.raises(KeyConflict):
        edit_store(ledger, replace(command, name="Outra"), "token", "csrf")
    with pytest.raises(Outdated):
        edit_store(ledger, replace(command, key=uuid4()), "token", "csrf")
    assert len(ledger.writes) == 1


@pytest.mark.parametrize("name", ["", "   ", "A" * 81, "Aurora\nFC", "A\u202eB"])
def test_invalid_name_does_not_create_a_receipt(name: str) -> None:
    ledger = Ledger()
    with pytest.raises(InvalidName):
        edit_store(ledger, Edit(uuid4(), ledger.store.tag, name), "token", "csrf")
    assert ledger.writes == []
