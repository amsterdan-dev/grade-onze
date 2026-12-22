from dataclasses import replace
from uuid import UUID

import pytest

from marketplace.modules.platform.application.tasks import Task, handle


class Actions:
    def __init__(self) -> None:
        self.approved = True
        self.exported = False
        self.cleanup = False
        self.matched: list[UUID] = []

    def export(self, actor: UUID) -> bool:
        self.exported = self.approved
        return self.exported

    def purge(self) -> None:
        self.cleanup = True

    def reconcile(self, reference: UUID) -> bool:
        self.matched.append(reference)
        return True


def test_revoked_export_does_not_interrupt_platform_reconciliation() -> None:
    actions = Actions()
    actions.approved = False
    export = Task("export", UUID(int=101), None)
    assert handle(export, actions) == "revoked"
    assert not actions.exported
    assert handle(Task("reconcile", None, UUID(int=7)), actions) == "done"
    assert actions.matched == [UUID(int=7)]
    assert handle(replace(export, actor=None), actions) == "held"


@pytest.mark.parametrize(
    "task",
    [
        Task("export", None, None),
        Task("unknown", None, UUID(int=3)),
        Task("reconcile", UUID(int=1), UUID(int=7)),
        Task("reconcile", None, None),
        Task("cleanup", UUID(int=1), None),
    ],
)
def test_missing_or_inconsistent_authority_is_held(task: Task) -> None:
    actions = Actions()
    assert handle(task, actions) == "held"
    assert not actions.cleanup
    assert not actions.exported
    assert not actions.matched
