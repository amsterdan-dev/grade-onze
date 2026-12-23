import json
from hashlib import sha256
from uuid import UUID, uuid4

from ..domain.window import CampaignConflict, CampaignDenied, check, choose, close, confirmed_name
from .ports import Credentials as Credentials
from .ports import Desk, Document, Transaction
from .summary import Summary, current


class SnapshotChanged(Exception):
    pass


def allow(condition: object) -> None:
    if not condition:
        raise CampaignDenied


def uniform(desk: Desk, state: Summary, member: UUID, verb: str, body: Document) -> None:
    allow(member == state.me)
    choose(state.phase, state.now, state.deadline, state.ordered)
    revision = body["revision"]
    check(revision == state.own["revision"])
    if verb == "release":
        check(state.own["choice"])
        desk.roster.release(member)
        desk.journal.choose(member, revision, {})
        return
    choice = body["choice"].copy()
    groups = set(choice["sizes"])
    if state.rules["profile"] == "kit":
        check(groups == {"kit", "shorts", "socks"})
    else:
        check(bool(groups) and groups <= {"blue", "white"})
    choice["name"] = confirmed_name(choice["name"])
    desk.roster.assign(member, choice["number"])
    desk.journal.choose(member, revision, choice)


def settle(desk: Desk, state: Summary) -> None:
    allow(state.data["editor"])
    check(state.phase in ("open", "review", "refunding"))
    if state.phase != "refunding":
        if state.now >= state.deadline:
            desk.sales.expire()
            state = current(desk)
        phase = close(state.phase, state.now, state.deadline, state.grade.met, state.blocked)
        desk.journal.advance(phase)
    else:
        phase = state.phase
    if phase == "refunding":
        desk.sales.compensate()


def payments(
    desk: Desk, state: Summary, member: UUID, key: UUID, verb: str, body: Document
) -> None:
    allow(state.data["editor"] or member == state.me)
    check(member in state.registrations)
    if verb == "order":
        allow(member == state.me)
        choose(state.phase, state.now, state.deadline, state.ordered)
        check(state.own["choice"] and body["revision"] == state.own["revision"])
        selected = state.own["choice"]["sizes"]
        prices = {k: p for k, p in state.rules["prices"].items() if k in selected}
        desk.sales.open(member, body["revision"], prices)
    elif verb == "adjust":
        allow(state.data["editor"])
        check(state.phase in ("open", "review", "released"))
        line = UUID(body["line_id"]) if body.get("line_id") else None
        desk.sales.adjust(member, key, body["amount_cents"], line)
    else:
        event = body["event"]
        adjustment = UUID(body["adjustment_id"]) if body.get("adjustment_id") else None
        if adjustment or event not in ("issue", "timeout", "capture", "expire", "reconcile"):
            allow(state.data["editor"])
        else:
            allow(member == state.me)
        desk.sales.event(member, key, event, adjustment)
        if state.phase == "refunding" and state.data["editor"]:
            desk.sales.compensate()


def apply(desk: Desk, key: UUID, verb: str, body: Document) -> None:
    if verb in ("create", "revise"):
        revision = body.get("revision", 0)
        check(verb == "create" or revision > 0)
        desk.journal.propose(revision, body["proposal"])
        return
    state = current(desk, "uniform" if verb == "uniform" else "write")
    if verb in ("invite", "join", "accept", "revoke"):
        if verb == "accept":
            allow(state.data["captain"])
        elif verb == "join":
            allow(state.data["invitation_id"])
        else:
            allow(state.data["captain"] or state.data["editor"])
        desk.journal.enroll(verb, body)
        return
    if verb == "close":
        settle(desk, state)
    else:
        member = UUID(body["registration_id"])
        if verb in ("uniform", "release"):
            uniform(desk, state, member, verb, body)
            return
        payments(desk, state, member, key, verb, body)
    after = current(desk)
    # Admission advances the revision in PostgreSQL, including when the
    # reconciler receives the notice. Batch removals advance it once here.
    if state.lines - after.lines:
        desk.journal.advance(None, changed=True)
    if (
        verb == "event"
        and body["event"] == "expire"
        and state.me
        and str(state.me) == body["registration_id"]
        and state.me in state.obligations
        and state.me not in after.obligations
    ):
        desk.roster.release(state.me)
    if after.data["editor"]:
        # Expired reservations and fully settled cancellations release their
        # number. No change to another athlete's still valid, unpaid choice.
        candidates = set(desk.roster.numbers()) - after.obligations
        if after.phase == "open":
            candidates &= after.buyers
        if after.phase in ("open", "review", "refunding"):
            for registration in sorted(candidates):
                desk.roster.release(registration)
        if after.phase == "refunding" and not after.blocked and not after.lines:
            desk.journal.advance("cancelled")


class CampaignService:
    def __init__(self, transaction: Transaction) -> None:
        self.transaction = transaction

    def read(self, user: Credentials, campaign: UUID | None = None) -> Document:
        for _ in range(3):
            try:
                with self.transaction(user, campaign or UUID(int=0), True) as desk:
                    if campaign is None:
                        return desk.journal.directory()
                    return current(desk).view(desk)
            except SnapshotChanged:
                continue
        raise CampaignConflict

    def change(
        self, user: Credentials, key: UUID, campaign: UUID | None, verb: str, body: Document
    ) -> Document:
        operation = json.dumps([str(campaign), verb, body], sort_keys=True, separators=(",", ":"))
        digest = sha256(operation.encode()).hexdigest()
        target = campaign or uuid4()
        with self.transaction(user, target, False) as desk:
            prior = desk.journal.prior(key, digest)
            if prior is None:
                apply(desk, key, verb, body)
                desk.journal.record(key, digest, verb)
        # A second athlete may confirm a first choice under a shared lock.
        # Re-read after commit so choices, numbers and money use one snapshot,
        # including on retries after losing a response.
        return self.read(user, prior or target)
