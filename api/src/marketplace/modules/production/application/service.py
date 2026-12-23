"""Every decision applies to one campaign lock and one local commit."""

import json
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from typing import Protocol
from uuid import UUID

from ..domain.bench import compensable, handle, materials, release, require
from .port import Data, User


class Resources(Protocol):
    def reserve(self, start: datetime, hours: int, materials: dict[str, int]) -> None: ...
    def status(self) -> Data: ...
    def release(self) -> None: ...


@dataclass(frozen=True)
class Bench:
    grid: int
    phase: str
    met: bool
    blocked: bool
    approved: bool
    targets: list[Data]
    lot: Data
    events: list[Data]
    resources: Resources
    prior: Callable[[UUID, str], Data | None]
    save: Callable[[UUID, str, Data, Data, Data], None]
    compensate: Callable[[], None]

    def pending_obligation(self, piece: Data) -> bool:
        return any(
            t["line"] == piece["line"] and t["component"] == piece["component"]
            for t in self.targets
        )

    def blockers(self) -> list[str]:
        reasons = []
        if not self.met:
            reasons.append("A grade não alcança o mínimo de cada grupo.")
        if self.blocked:
            reasons.append("Há pagamentos ou devoluções por conferir.")
        if not self.approved:
            reasons.append("A capitã precisa aprovar a arte e a grade atuais.")
        if any(p["state"] == "held" for p in self.lot["pieces"]):
            reasons.append("Confira o resultado físico das peças interrompidas.")
        if self.phase not in ("review", "released"):
            reasons.append("Esta campanha não permite uma nova autorização.")
        return reasons

    def plan(self, body: Data) -> Data:
        lot = release(self.lot, body, self.targets, self.grid)
        slot = body if body["action"] == "release" else self.resources.status()
        require(slot.get("start"))
        self.resources.reserve(datetime.fromisoformat(slot["start"]), slot["hours"], materials(lot))
        return lot

    def apply(self, body: Data) -> Data:
        require(body["grid_revision"] == self.grid)
        action = body["action"]
        require(self.phase == ("review" if action == "release" else "released"))
        if action in ("release", "resume", "start", "finish"):
            require(not self.blockers())
        if action in ("release", "resume"):
            return self.plan(body)
        if action == "compensate":
            require(not self.met and compensable(self.lot, body))
            return self.lot
        if action in ("start", "finish"):
            require(self.grid == self.lot["grid_revision"])
        if action == "reuse":
            require(
                all(
                    self.pending_obligation(piece)
                    for piece in self.lot["pieces"]
                    if piece["id"] in body["pieces"]
                )
            )
        return handle(self.lot, body)


class Factory:
    def __init__(
        self, session: Callable[[User, UUID, bool], AbstractContextManager[Bench]]
    ) -> None:
        self.session = session

    def read(self, user: User, campaign: UUID) -> Data:
        with self.session(user, campaign, False) as bench:
            blockers = bench.blockers()
            return bench.lot | {
                "campaign_id": str(campaign),
                "grid_revision": bench.grid,
                "blockers": blockers,
                "ready": not blockers,
                "capacity": bench.resources.status(),
                "events": bench.events,
                "pieces": [
                    p | {"required": bench.pending_obligation(p)} for p in bench.lot["pieces"]
                ],
            }

    def change(self, user: User, campaign: UUID, key: UUID, body: Data) -> Data:
        fingerprint = sha256(
            json.dumps(["bench", str(campaign), body], sort_keys=True).encode()
        ).hexdigest()
        with self.session(user, campaign, True) as bench:
            prior = bench.prior(key, fingerprint)
            if prior is not None:
                return prior | {"replay": True, "authorized": False}
            lot = bench.apply(body)
            action = body["action"]
            receipt = {
                "order_id": lot["order_id"],
                "revision": lot["revision"],
                "action": action,
                "replay": False,
                "pieces": body["pieces"],
                "authorized": action == "start",
            }
            bench.save(key, fingerprint, body, receipt, lot)
            if action == "compensate":
                bench.resources.release()
                bench.compensate()
            return receipt
