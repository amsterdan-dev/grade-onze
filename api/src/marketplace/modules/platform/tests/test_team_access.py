from dataclasses import replace
from uuid import UUID, uuid4

import pytest

from marketplace.modules.platform.application.team_access import TeamAccess, Unavailable
from marketplace.modules.platform.application.team_invites import TeamTarget
from marketplace.modules.platform.domain.team_access import (
    Access,
    Action,
    Change,
    InvalidChange,
    Preview,
    confirm,
)

host = "nascente.localhost"
owner = "dona@example.test"
member = "nova@example.test"
preview = Preview(uuid4(), host, uuid4(), 2, 1, uuid4(), 1, member, Access.READER)


@pytest.mark.parametrize(
    ("initial", "action", "expected"),
    [
        (Access.READER, Action.EDIT, Access.EDITOR),
        (Access.EDITOR, Action.READ, Access.READER),
        (Access.READER, Action.REMOVE, Access.INACTIVE),
        (Access.EDITOR, Action.REMOVE, Access.INACTIVE),
        (Access.READER, Action.TRANSFER, Access.OWNER),
        (Access.EDITOR, Action.TRANSFER, Access.OWNER),
    ],
)
def test_change_requires_an_exact_confirmation(
    initial: Access, action: Action, expected: Access
) -> None:
    before = replace(preview, access=initial)
    decision = confirm(before, action, "FIC-004051", f"{action.value} {host} {member}")
    assert decision.after == expected
    assert member not in repr(decision)
    assert decision.before == before


def test_another_store_action_address_or_invalid_reference_cannot_confirm() -> None:
    for text in (
        "",
        f"editar outra.localhost {member}",
        f"editar {host} {owner}",
        f"transferir {host} {member}",
    ):
        with pytest.raises(InvalidChange):
            confirm(preview, Action.EDIT, "FIC-004051", text)
    with pytest.raises(InvalidChange):
        confirm(preview, Action.EDIT, "real", f"editar {host} {member}")


def test_no_self_change_reactivation_or_no_op() -> None:
    for before in (
        replace(preview, member=preview.owner),
        replace(preview, access=Access.INACTIVE),
        replace(preview, access=Access.OWNER),
        replace(preview, access=Access.EDITOR),
    ):
        with pytest.raises(InvalidChange):
            confirm(before, Action.EDIT, "FIC-004051", f"editar {host} {member}")


def test_host_allowlist_applies_before_any_write() -> None:
    class Journal:
        def inspect(self, protocol: UUID, address: str, principal: str, recipient: str) -> Preview:
            raise AssertionError

        def receipt(self, target: TeamTarget, reference: str) -> Access | None:
            raise AssertionError

        def save(self, decision: Change) -> None:
            raise AssertionError

    desk = TeamAccess(Journal(), frozenset(["outra.localhost"]))
    with pytest.raises(Unavailable):
        desk.inspect(preview.protocol, host, owner, member)
    with pytest.raises(Unavailable):
        desk.apply(preview, Action.EDIT, "FIC-004051", f"editar {host} {member}")
