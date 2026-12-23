"""Adapt campaign snapshots to the studios. Keep all writes on the campaign connection."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection

from marketplace.modules.artwork.public import ArtworkJournal, Studio, preview
from marketplace.modules.campaigns.public import (
    CampaignConflict,
    CampaignDenied,
    Credentials,
    Desk,
    Document,
    Summary,
    current,
    size_matrix,
)
from marketplace.modules.inventory.public import Capacity
from marketplace.modules.production.public import Bench, OrderJournal

from .campaigns import StoreCampaigns

type User = tuple[str, str, str]


def retry(desk: Desk, read: Callable[[UUID], Document]) -> Callable[[UUID, str], Document | None]:
    def prior(key: UUID, digest: str) -> Document | None:
        if desk.journal.prior(key, digest) is None:
            return None
        receipt = read(key)
        if not receipt:
            raise CampaignConflict
        return receipt

    return prior


def targets(state: Summary, art: Document, names: Document) -> list[Document]:
    proofs = {p["group"]: p for p in art["proofs"]}
    items = []
    for piece in state.grade.pieces:
        choice = state.registrations[piece.member]["choice"]
        proof = proofs[piece.group]
        components = {piece.color: piece.shirt, "shorts": piece.shorts, "socks": piece.socks}
        for component, size in components.items():
            if size:
                items.append(
                    {
                        "group": piece.group,
                        "line": str(piece.line),
                        "component": component,
                        "size": size,
                        "name": names[str(piece.member)],
                        "number": choice["number"],
                        "proof_id": proof["id"],
                        "art_revision": proof["revision"],
                        "sponsor": proof["sponsor"],
                    }
                )
    return sorted(items, key=lambda p: (p["number"], p["component"]))


def proof_board(state: Summary, campaign: UUID, journal: ArtworkJournal) -> Document:
    return preview(
        campaign,
        state.data["grid_revision"],
        state.rules.get("art_policy", "joint"),
        state.rules["art"],
        {str(k): v for k, v in state.grade.counts.items()},
        dict(state.grade.sizes),
        journal.read(),
    )


def creator_board(data: Document, campaign: UUID, journal: ArtworkJournal) -> Document:
    sizes = size_matrix(data["profile"])
    for item in data["totals"]:
        sizes[item["component"]][item["size"]] = item["units"]
    if data["profile"] == "kit":
        counts = {"kit": sum(sizes["blue"].values()) + sum(sizes["green"].values())}
    else:
        counts = {color: sum(row.values()) for color, row in sizes.items()}
    board = preview(
        campaign,
        data["grid_revision"],
        data["policy"],
        data["art"],
        counts,
        sizes,
        journal.read(),
    )
    board.update(released=data["phase"] == "released", order_revision=data["order_revision"])
    return board


class Workshop:
    def __init__(self, stores: StoreCampaigns) -> None:
        self.stores = stores

    # Read Committed lets concurrent panels touch last_seen without a stale
    # snapshot. After enrollment closes, the campaign's shared row lock holds
    # the grid, artwork and order stable against all workshop writers.
    @contextmanager
    def studio(self, user: User, campaign: UUID, write: bool) -> Iterator[Studio]:
        with self.stores.checkout(Credentials(*user), campaign, snapshot=False) as (desk, db, shop):
            journal = ArtworkJournal(db, shop, campaign)

            def save(key: UUID, digest: str, receipt: Document, versions: Document) -> None:
                desk.journal.record(key, digest, receipt["action"])
                journal.record(key, receipt, versions)

            context = journal.context(write)
            if context is not None:
                board = creator_board(context, campaign, journal)
                yield Studio(board, True, False, retry(desk, journal.read), save)
                return

            state = current(desk, "write" if write else "shared")
            if not (state.data["editor"] or state.data["captain"]):
                raise CampaignDenied
            if state.phase not in ("review", "released"):
                raise CampaignConflict
            board = proof_board(state, campaign, journal)
            revision = OrderJournal(db, shop, campaign).revision()
            board.update(released=state.phase == "released", order_revision=revision)
            yield Studio(
                board,
                state.data["editor"],
                state.data["captain"],
                retry(desk, journal.read),
                save,
            )

    @contextmanager
    def factory(self, user: User, campaign: UUID, write: bool) -> Iterator[Bench]:
        with self.stores.checkout(Credentials(*user), campaign, snapshot=False) as (desk, db, shop):
            state = current(desk, "write" if write else "shared")
            if not state.data["editor"]:
                raise CampaignDenied
            if state.phase not in ("review", "released", "refunding", "cancelled"):
                raise CampaignConflict
            yield self._bench(desk, db, shop, campaign, state)

    @staticmethod
    def _bench(desk: Desk, db: Connection, shop: UUID, campaign: UUID, state: Summary) -> Bench:
        journal = OrderJournal(db, shop, campaign)
        data = journal.read()
        art = proof_board(state, campaign, ArtworkJournal(db, shop, campaign))
        lot = data["lot"] or {"order_id": None, "revision": 0, "state": "waiting", "pieces": []}

        def save(
            key: UUID, digest: str, body: Document, receipt: Document, order: Document
        ) -> None:
            desk.journal.record(key, digest, "factory_" + body["action"])
            journal.record(key, body, receipt, order)

        def compensate() -> None:
            desk.sales.compensate()
            after = current(desk)
            if state.lines - after.lines:
                desk.journal.advance(None, changed=True)
            for member in sorted(set(desk.roster.numbers()) - after.obligations):
                desk.roster.release(member)
            if not after.lines and not after.blocked:
                desk.journal.advance("cancelled")

        return Bench(
            state.data["grid_revision"],
            state.phase,
            state.grade.met,
            state.blocked,
            all(p["approved"] for p in art["proofs"]),
            targets(state, art, data["names"]),
            lot,
            data["events"],
            Capacity(db, shop, campaign),
            retry(desk, journal.read),
            save,
            compensate,
        )
