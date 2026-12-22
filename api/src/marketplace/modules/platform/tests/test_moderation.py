from contextlib import nullcontext
from dataclasses import replace
from unittest.mock import Mock
from uuid import UUID

import pytest

from marketplace.modules.platform.application.moderation import Desk, Moderation
from marketplace.modules.platform.application.stores import AccessDenied
from marketplace.modules.platform.application.team_keys import Authenticator, Context, Key, Owner
from marketplace.modules.platform.domain.moderation import Suspension, Target
from marketplace.modules.platform.domain.suspension import Reason

host = "central.localhost"
context = Context(host, "https://" + host, "first", "proof")
key = Key(b"device", b"public", 0)
operator = Owner(UUID(int=201), "operadora@example.test", 1, key)
north = Target(UUID(int=4), "campo.localhost", "Campo FC", 1)
south = Target(UUID(int=5), "campo-sul.localhost", "Campo FC", 1)
decision = Suspension(north, Reason.COMMERCIAL)


def desk(owner: Owner = operator) -> tuple[Moderation, Mock, Mock]:
    repo = Mock(spec=Desk)
    repo.operator.return_value = (owner, context.csrf)
    device = Mock(spec=Authenticator)
    device.verify.return_value = key
    device.options.return_value = {}
    return Moderation(lambda: nullcontext(repo), device), repo, device


@pytest.mark.parametrize(
    "substitute",
    [
        None,
        replace(decision, reason=Reason.SECURITY),
        replace(decision, target=south),
        replace(decision, target=replace(north, id=south.id)),
        replace(decision, target=replace(north, host=south.host)),
        replace(decision, target=replace(north, revision=2)),
        replace(decision, target=replace(north, name="Outras")),
    ],
)
def test_even_a_valid_signature_cannot_move_to_a_different_decision(
    substitute: Suspension | None,
) -> None:
    service, repo, device = desk()
    trial, _ = service.begin(context, decision)
    repo.take.return_value = trial
    with pytest.raises(AccessDenied):
        service.complete(context, trial.id, {}, substitute)
    repo.take.assert_called_once()
    device.verify.assert_not_called()
    repo.finish.assert_not_called()


def test_reading_does_not_authorize_suspending_or_using_a_second_session() -> None:
    service, repo, _ = desk()
    trial, _ = service.begin(context, None)
    repo.take.return_value = trial
    for attempt, action in ((context, decision), (replace(context, token="second"), None)):
        with pytest.raises(AccessDenied):
            service.complete(attempt, trial.id, {}, action)
    repo.finish.assert_not_called()


def test_registration_never_opens_the_queue() -> None:
    service, repo, _ = desk(replace(operator, key=None))
    with pytest.raises(AccessDenied):
        service.begin(context, decision)
    trial, _ = service.begin(context, None)
    repo.take.return_value = trial
    repo.register.return_value = True
    assert service.complete(context, trial.id, {}, None) is None
    repo.finish.assert_not_called()


def test_invalid_csrf_does_not_issue_a_challenge_or_end_the_session() -> None:
    service, repo, _ = desk()
    invalid = replace(context, csrf="unrelated")
    with pytest.raises(AccessDenied):
        service.begin(invalid, None)
    with pytest.raises(AccessDenied):
        service.logout(invalid)
    repo.end.assert_not_called()
    repo.issue.assert_not_called()


def test_unverified_or_different_key_never_opens_the_queue() -> None:
    service, repo, device = desk()
    for response in (None, replace(key, credential=b"second")):
        trial, _ = service.begin(context, None)
        repo.take.return_value = trial
        device.verify.return_value = response
        with pytest.raises(AccessDenied):
            service.complete(context, trial.id, {}, None)
    repo.finish.assert_not_called()


def test_empty_scope_is_not_a_refusal() -> None:
    service, repo, _ = desk()
    trial, _ = service.begin(context, decision)
    repo.take.return_value = trial
    repo.finish.return_value = []
    assert service.complete(context, trial.id, {}, decision) == []
    repo.finish.return_value = None
    with pytest.raises(AccessDenied):
        service.complete(context, trial.id, {}, decision)
