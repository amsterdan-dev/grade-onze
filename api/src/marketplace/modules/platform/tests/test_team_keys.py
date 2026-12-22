from contextlib import nullcontext
from dataclasses import replace
from uuid import UUID, uuid4

import pytest

from marketplace.modules.platform.application.stores import AccessDenied, Session
from marketplace.modules.platform.application.team_keys import (
    Context,
    Intent,
    Key,
    Member,
    Owner,
    TeamKeys,
    Trial,
)
from marketplace.modules.platform.domain.team_access import Access, Action, Change, Preview
from marketplace.modules.platform.infrastructure.passkeys import Passkeys

local = Context("vale.localhost", "https://vale.localhost", "session", "csrf")
key = Key(b"device", b"public", 0)
roster = [Member("leitora@example.test", "viewer", uuid4())]


class Memory:
    def __init__(self) -> None:
        self.current = Owner(uuid4(), "dona@example.test", 1, None)
        self.identity = self.current.actor
        self.trials: dict[UUID, Trial] = {}
        self.active = True
        self.reads = 0
        self.proposal = Preview(
            uuid4(),
            local.host,
            self.current.actor,
            1,
            1,
            uuid4(),
            1,
            roster[0].email,
            Access.READER,
        )
        self.queued: Change | None = None
        self.applied: list[Change] = []

    def session(self, token: str) -> Session:
        assert token == local.token
        return Session(self.current.actor, local.csrf, False)

    def verify(self, email: str, password: str) -> UUID:
        assert email == self.current.email
        assert password == "maçã"
        return self.identity

    def owner(self, actor: UUID) -> Owner | None:
        assert actor == self.current.actor
        return self.current if self.active else None

    def issue(self, token: str, owner: Owner, trial: Trial) -> None:
        self.trials[trial.id] = trial

    def take(self, token: str, owner: Owner, trial_id: UUID) -> Trial | None:
        return self.trials.pop(trial_id, None)

    def register(self, owner: Owner, key: Key) -> bool:
        assert self.current.key is None
        self.current = replace(owner, key=key)
        return True

    def advance(self, owner: Owner, counter: int) -> bool:
        return owner.key is not None and counter > owner.key.counter

    def roster(self, owner: Owner) -> list[Member]:
        self.reads += 1
        return roster

    def preview(self, owner: Owner, ticket: UUID) -> Preview | None:
        return self.proposal if ticket == roster[0].preview else None

    def issue_change(
        self, token: str, owner: Owner, trial: Trial, ticket: UUID, change: Change
    ) -> None:
        self.queued = change
        self.issue(token, owner, trial)

    def apply(self, owner: Owner, counter: int, ticket: UUID, after: Access) -> str | None:
        if not self.queued or self.queued.before != self.proposal or self.queued.after != after:
            return None
        self.applied.append(self.queued)
        return self.queued.reference


class Auth:
    result: Key | None = key

    def options(self, host: str, owner: Owner, trial: Trial) -> dict[str, object]:
        return {}

    def verify(
        self, context: Context, owner: Owner, trial: Trial, credential: dict[str, object]
    ) -> Key | None:
        return self.result


def test_registering_never_opens_the_roster_and_proof_cannot_be_replayed() -> None:
    repo, auth = Memory(), Auth()
    service = TeamKeys(lambda _: nullcontext(repo), auth)
    first, _ = service.begin(local, "mac\u0327a\u0303")
    assert first.register
    assert service.complete(local, first.id, {}) is None
    assert repo.reads == 0
    second, _ = service.begin(local, "maçã")
    assert not second.register
    assert second.challenge != first.challenge
    auth.result = replace(key, counter=1)
    assert service.complete(local, second.id, {}) == roster
    with pytest.raises(AccessDenied):
        service.complete(local, second.id, {})
    assert repo.reads == 1


def test_owner_must_match_the_password_and_still_hold_authority_at_use() -> None:
    repo = Memory()
    service = TeamKeys(lambda _: nullcontext(repo), Auth())
    repo.identity = uuid4()
    with pytest.raises(AccessDenied):
        service.begin(local, "maçã")
    assert not repo.trials
    repo.identity = repo.current.actor
    trial, _ = service.begin(local, "maçã")
    repo.active = False
    with pytest.raises(AccessDenied):
        service.complete(local, trial.id, {})
    assert repo.current.key is None


@pytest.mark.parametrize("answer", [None, key, replace(key, credential=b"other", counter=3)])
def test_rejected_response_is_final_even_if_the_next_proof_is_correct(answer: Key | None) -> None:
    repo, auth = Memory(), Auth()
    repo.current = replace(repo.current, key=key)
    service = TeamKeys(lambda _: nullcontext(repo), auth)
    trial, _ = service.begin(local, "maçã")
    auth.result = answer
    with pytest.raises(AccessDenied):
        service.complete(local, trial.id, {})
    auth.result = replace(key, counter=4)
    with pytest.raises(AccessDenied):
        service.complete(local, trial.id, {})
    assert repo.reads == 0


def test_origin_includes_port_and_registration_cannot_replace_an_existing_key() -> None:
    repo = Memory()
    service = TeamKeys(lambda _: nullcontext(repo), Auth())
    another = replace(local, origin=local.origin + ":8443")
    trial, _ = service.begin(local, "maçã")
    with pytest.raises(AccessDenied):
        service.complete(another, trial.id, {})
    assert repo.current.key is None
    trial, _ = service.begin(local, "maçã")
    repo.current = replace(repo.current, key=replace(key, credential=b"existing"))
    with pytest.raises(AccessDenied):
        service.complete(local, trial.id, {})
    assert repo.reads == 0
    assert repo.current.key is not None
    assert repo.current.key.credential == b"existing"


def test_no_credential_material_in_debug_output_or_malformed_answer() -> None:
    owner = replace(Memory().current, key=key)
    trial = Trial(uuid4(), b"challenge-value", False)
    display = repr((owner, local, trial, roster))
    for value in (owner.email, local.token, "challenge-value", "device", "public", roster[0].email):
        assert value not in display
    assert Passkeys().verify(local, owner, trial, {"response": {"clientDataJSON": "!"}}) is None


edit = Intent(roster[0].preview, local.host, roster[0].email, Action.EDIT)


def panel() -> tuple[Memory, TeamKeys]:
    repo = Memory()
    repo.current = replace(repo.current, key=key)
    auth = Auth()
    auth.result = replace(key, counter=1)
    return repo, TeamKeys(lambda _: nullcontext(repo), auth)


@pytest.mark.parametrize(
    ("action", "result"),
    [
        (Action.EDIT, Access.EDITOR),
        (Action.REMOVE, Access.INACTIVE),
        (Action.TRANSFER, Access.OWNER),
    ],
)
def test_confirmed_action_returns_a_receipt_only_once(action: Action, result: Access) -> None:
    repo, service = panel()
    intent = replace(edit, action=action)
    trial, _ = service.begin_change(local, "maçã", intent)
    reference = service.complete_change(local, trial.id, {}, intent)
    assert repo.applied == [Change(repo.proposal, result, reference)]
    with pytest.raises(AccessDenied):
        service.complete_change(local, trial.id, {}, intent)
    assert len(repo.applied) == 1


@pytest.mark.parametrize(
    "other",
    [
        replace(edit, preview=uuid4()),
        replace(edit, host="outra.localhost"),
        replace(edit, recipient="outra@example.test"),
        replace(edit, action=Action.REMOVE),
    ],
)
def test_switching_a_field_consumes_the_proof_without_changing_access(other: Intent) -> None:
    repo, service = panel()
    trial, _ = service.begin_change(local, "maçã", edit)
    with pytest.raises(AccessDenied):
        service.complete_change(local, trial.id, {}, other)
    with pytest.raises(AccessDenied):
        service.complete_change(local, trial.id, {}, edit)
    assert not repo.applied


def test_preview_cannot_be_used_by_another_actor_or_for_a_noop() -> None:
    repo, service = panel()
    for intent in [
        replace(edit, action=Action.READ),
        replace(edit, host="outra.localhost"),
        replace(edit, recipient="outra@example.test"),
        replace(edit, preview=uuid4()),
    ]:
        with pytest.raises(AccessDenied):
            service.begin_change(local, "maçã", intent)
    repo.proposal = replace(repo.proposal, owner=uuid4())
    with pytest.raises(AccessDenied):
        service.begin_change(local, "maçã", edit)
    assert not repo.trials


def test_read_and_write_proofs_are_distinct_and_a_new_revision_revokes_the_preview() -> None:
    repo, service = panel()
    read, _ = service.begin(local, "maçã")
    with pytest.raises(AccessDenied):
        service.complete_change(local, read.id, {}, edit)
    write, _ = service.begin_change(local, "maçã", edit)
    with pytest.raises(AccessDenied):
        service.complete(local, write.id, {})
    pending, _ = service.begin_change(local, "maçã", edit)
    repo.proposal = replace(repo.proposal, member_revision=2)
    with pytest.raises(AccessDenied):
        service.complete_change(local, pending.id, {}, edit)
    assert not repo.applied
    assert repo.reads == 0
