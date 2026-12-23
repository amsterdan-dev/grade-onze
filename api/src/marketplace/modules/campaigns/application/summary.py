"""Build the grid only from paid, uncancelled units in the commercial ledger."""

from datetime import datetime
from uuid import UUID

from ..domain.grid import Grid, Piece, grid
from ..domain.window import Phase
from .ports import Desk, Document, Purchase


class Summary:
    def __init__(self, data: Document, sales: tuple[Purchase, ...]) -> None:
        self.data = data
        self.rules: Document = data["rules"]
        self.phase: Phase = data["phase"]
        self.now = datetime.fromisoformat(data["clock"])
        self.deadline = datetime.fromisoformat(data["closes_at"])
        self.registrations: dict[UUID, Document] = {UUID(m["id"]): m for m in data["members"]}
        self.me = UUID(data["registration_id"]) if data["registration_id"] else None
        self.own = self.registrations.get(self.me, {}) if self.me else {}
        self.purchases = {sale.member: sale for sale in sales}
        self.ordered = self.me in self.purchases
        self.blocked = any(sale.blocked for sale in sales)
        self.obligations = {s.member for s in sales if s.active or s.blocked}
        self.buyers = set(self.purchases)
        self.lines = frozenset(line for sale in sales for line, _ in sale.active)
        self.grade = self.calculate(sales)

    def calculate(self, sales: tuple[Purchase, ...]) -> Grid:
        pieces = []
        for sale in sales:
            choice = self.registrations[sale.member]["choice"]
            for line, group in sale.active:
                sizes = choice["sizes"]
                pieces.append(
                    Piece(
                        sale.member,
                        line,
                        group,
                        choice["role"],
                        sizes[group],
                        shorts=sizes.get("shorts"),
                        socks=sizes.get("socks"),
                    )
                )
        return grid(self.rules["profile"], self.rules["minimum"], pieces)

    def follow_up(self, numbers: dict[UUID, int]) -> list[Document]:
        if not self.data["captain"] or self.phase in ("draft", "cancelled"):
            return []
        accepting = self.phase == "open" and self.now < self.deadline
        tasks = []
        # campaign_detail orders ALL accepted registrations by joined_at, then id.
        # Number the full roster before filtering so resolved tasks never
        # renumber other members. A shirt number need not be exclusive.
        for seat, member in enumerate(self.registrations, start=1):
            sale = self.purchases.get(member)
            number = numbers.get(member)
            if sale is None and accepting:
                step = "choose_uniform" if number is None else "place_order"
            elif sale and sale.blocked:
                can_act = accepting and not sale.paid and number is not None
                step = "check_order" if can_act else "store_review"
            else:
                continue
            tasks.append({"seat": seat, "number": number, "next_step": step})
        return tasks

    def view(self, desk: Desk) -> Document:
        registered = self.me is not None or self.data["editor"] or self.data["captain"]
        numbers = desk.roster.numbers() if registered else {}
        taken = {n for m, n in numbers.items() if m != self.me and self.rules["exclusive"]}
        roster = [
            {"number": n, "role": self.registrations[m]["choice"]["role"], "mine": m == self.me}
            for m, n in sorted(numbers.items(), key=lambda pair: pair[1])
        ]
        result = {
            key: self.data[key]
            for key in (
                "id",
                "phase",
                "closes_at",
                "accepted_at",
                "revision",
                "grid_revision",
                "registration_id",
                "editor",
                "captain",
                "invitation_id",
                "invitations",
                "history",
            )
        }
        result.update(
            {
                key: self.rules[key]
                for key in ("model", "profile", "exclusive", "minimum", "prices", "art")
            }
        )
        result.update(
            # Existing clients know five commercial phases. The workshop may
            # still suspend a released order during the commercial review.
            phase="review" if self.phase == "released" else self.phase,
            in_production=self.phase == "released",
            art_policy=self.rules.get("art_policy", "joint"),
            team=self.rules["name"],
            counts=self.grade.counts,
            missing=self.grade.missing,
            sizes=self.grade.sizes,
            available_numbers=[n for n in range(1, 100) if n not in taken],
            roster=roster,
            follow_up=self.follow_up(numbers),
            member_revision=self.own.get("revision", 0),
            choice=self.own.get("choice") or None,
            ordered=self.ordered,
            invited=bool(self.data["invitation_id"]),
            expired=self.now >= self.deadline,
            blocked=self.blocked,
            receipts=desk.sales.receipts(numbers) if registered else [],
        )
        return result


def current(desk: Desk, mode: str = "read") -> Summary:
    data = desk.journal.detail(mode)
    full = data["captain"] or data["editor"] or data["registration_id"] is not None
    return Summary(data, desk.sales.purchases() if full else ())
