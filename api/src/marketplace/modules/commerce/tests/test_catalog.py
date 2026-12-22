from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

import pytest

from marketplace.modules.commerce.application.catalog import CatalogDesk, CatalogService
from marketplace.modules.commerce.application.purchases import Identity
from marketplace.modules.commerce.domain.catalog import (
    Catalog,
    CatalogConflict,
    Change,
    Create,
    Entry,
    InvalidCatalog,
    Record,
)

shirt = Entry("Camisa da torcida", 14990)
next_shirt = Entry("Maré de verão", 17850)
initial = Catalog("ORLA-27", 3, shirt, None)


def test_only_publication_changes_the_offer_and_withdrawal_preserves_newer_work() -> None:
    draft = initial.apply(Change("save", 3, next_shirt))
    assert draft == Catalog("ORLA-27", 4, shirt, next_shirt)
    withdrawn = draft.apply(Change("withdraw", 4, None))
    assert withdrawn == Catalog("ORLA-27", 5, None, next_shirt)
    live = withdrawn.apply(Change("publish", 5, None))
    assert live == Catalog("ORLA-27", 6, next_shirt, None)
    assert live.apply(Change("withdraw", 6, None)).draft == next_shirt
    assert initial == Catalog("ORLA-27", 3, shirt, None)


@pytest.mark.parametrize(
    "command",
    [Change("save", 2, next_shirt), Change("withdraw", 4, None), Change("publish", 3, None)],
)
def test_reject_stale_commands_and_missing_draft(command: Change) -> None:
    with pytest.raises(CatalogConflict):
        initial.apply(command)


def test_cannot_publish_a_duplicate_or_withdraw_twice() -> None:
    duplicate = initial.apply(Change("save", 3, shirt))
    with pytest.raises(CatalogConflict):
        duplicate.apply(Change("publish", 4, None))
    with pytest.raises(CatalogConflict):
        initial.apply(Change("withdraw", 3, None)).apply(Change("withdraw", 4, None))


@pytest.mark.parametrize("price", [True, 0, -1, 10_000_000, 1.2])
def test_only_whole_centavos_in_range(price: int) -> None:
    with pytest.raises(InvalidCatalog):
        Entry("Camisa", price)


@pytest.mark.parametrize("name", ["   ", "Oi", "a" * 81, "abc\u202edef", "camisa\nfoo"])
def test_only_printable_unambiguous_names(name: str) -> None:
    with pytest.raises(InvalidCatalog):
        Entry(name, 1)


def test_canonical_request_is_the_same_after_composition_and_trimming() -> None:
    assert Entry("  Mare\u0301   de verão  ", 17850) == next_shirt
    with pytest.raises(InvalidCatalog):
        Change("publish", 3, shirt)
    with pytest.raises(InvalidCatalog):
        Change("withdraw", 3, shirt)
    with pytest.raises(InvalidCatalog):
        Change("save", 3, None)


class Journal:
    def __init__(self) -> None:
        self.actor = uuid4()
        self.current = initial
        self.log: dict[tuple[UUID, UUID], Record] = {}
        self.locks = 0

    @contextmanager
    def transaction(self, host: str, identity: Identity) -> Iterator[CatalogDesk]:
        yield CatalogDesk(self, self.actor)

    def page(self, actor: UUID, after: str | None, limit: int) -> list[Catalog]:
        return [self.current]

    def create(self, actor: UUID, operation: UUID, command: Create) -> Catalog:
        return command.draft()

    def lock(self, actor: UUID, sku: str | None = None) -> Catalog:
        self.locks += 1
        return self.current

    def find(self, actor: UUID, operation: UUID) -> Record | None:
        return self.log.get((actor, operation))

    def save(self, actor: UUID, operation: UUID, record: Record) -> None:
        self.log[actor, operation] = record
        self.current = record.result


def test_replay_checks_permission_and_exact_intent_before_the_current_revision() -> None:
    repo = Journal()
    service = CatalogService(repo.transaction)
    host = "aurora.localhost"
    identity = Identity("local", "test")
    key = uuid4()
    request = Change("save", 3, next_shirt)
    saved = service.change(host, identity, key, request)
    published = service.change(host, identity, uuid4(), Change("publish", 4, None))
    assert service.change(host, identity, key, request) == saved
    with pytest.raises(CatalogConflict):
        service.change(host, identity, key, Change("save", 3, shirt))
    assert repo.locks == 4
    assert service.read(host, identity) == published
    assert len(repo.log) == 2


def test_creation_starts_as_a_private_draft_and_keeps_the_size_run() -> None:
    creation = Create("BRISA-27", shirt, ("GG", "P"))
    assert creation.sizes == ("P", "GG")
    draft = creation.draft()
    assert draft == Catalog("BRISA-27", 1, None, shirt, ("P", "GG"))
    live = draft.apply(Change("publish", 1, None))
    assert live.sizes == live.apply(Change("withdraw", 2, None)).sizes == creation.sizes


@pytest.mark.parametrize("sku", ["01", "B" * 49, "brisa", "-M-A", "AA-", "AB--CD", "ABC\n", "A/B"])
def test_invalid_stock_codes(sku: str) -> None:
    with pytest.raises(InvalidCatalog):
        Create(sku, shirt, ("M",))


@pytest.mark.parametrize("sizes", [(), ("M", "M"), ("P", "X")])
def test_reject_ambiguous_or_unavailable_variants(sizes: tuple[str, ...]) -> None:
    with pytest.raises(InvalidCatalog):
        Create("BRISA-27", shirt, sizes)


def test_same_revision_and_command_on_a_different_item_is_not_a_replay() -> None:
    repo = Journal()
    service = CatalogService(repo.transaction)
    identity = Identity("local", "test")
    key = uuid4()
    command = Change("save", 3, next_shirt)
    service.change("aurora.localhost", identity, key, command)
    repo.current = Catalog("BRISA-27", 3, shirt, None)
    with pytest.raises(CatalogConflict):
        service.change("aurora.localhost", identity, key, command, sku="BRISA-27")


def test_held_listing_accepts_a_private_draft_without_bypassing_the_restriction() -> None:
    blocked = Catalog("ORLA-27", 4, None, shirt, held=True)
    changed = blocked.apply(Change("save", 4, next_shirt))
    assert changed.held
    assert changed.draft == next_shirt
    assert changed.published is None
    with pytest.raises(CatalogConflict):
        changed.apply(Change("publish", 5, None))
