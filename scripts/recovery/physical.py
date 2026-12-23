"""Prepare an isolated, conditional finish instruction for the D8 rehearsal."""

import csv
import json
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text

from marketplace.bootstrap.api import app, workshop
from marketplace.bootstrap.database import database
from marketplace.modules.platform.tests.test_stores_http import AURORA, login
from marketplace.modules.production.application.port import Data, User
from marketplace.modules.production.application.service import Bench, Factory
from marketplace.modules.production.presentation.http import BenchReceipt, FactoryCommand


def prepare(user: User, campaign: UUID) -> Data:
    # Capture the real application's write set. It is only valid for this exact lot after
    # the observed cut. The source must still have a pending cut when PITR starts.
    changes: Data = {}

    def capture(key: UUID, digest: str, command: Data, receipt: Data, lot: Data) -> None:
        changes.update(key=str(key), digest=digest, command=command, receipt=receipt, after=lot)

    with workshop.factory(user, campaign, False) as bench:
        (piece,) = [p for p in bench.lot["pieces"] if p["state"] == "pending"]
        fields = {
            "grid_revision": bench.grid,
            "order_id": bench.lot["order_id"],
            "revision": bench.lot["revision"],
            "pieces": [piece["id"]],
        }

        def command(action: str) -> Data:
            return FactoryCommand.model_validate(fields | {"action": action}).model_dump(
                mode="json", exclude_none=True
            )

        started = bench.apply(command("start"))

        @contextmanager
        def preview(_user: User, _campaign: UUID, _write: bool) -> Iterator[Bench]:
            yield replace(bench, lot=started, save=capture)

        reply = Factory(preview).change(user, campaign, uuid4(), command("finish"))
        receipt = BenchReceipt.model_validate(reply)
        if receipt.authorized or receipt.replay or receipt.action != "finish":
            raise RuntimeError("D8 · conclusão inválida")
        changes["before"] = started
    return changes


def main() -> None:
    if (
        os.getenv("ENVIRONMENT") != "test"
        or os.getenv("DB_HOST", "db") != "db"
        or sys.stdout.isatty()
    ):
        raise SystemExit("D8 requer o ensaio isolado e saída redirecionada.")
    with database("grade_schema", "MIGRATION_PASSWORD").connect() as db:
        db.execute(
            text("SELECT set_config('app.store_id', :shop, true)"), {"shop": str(UUID(int=1))}
        )
        campaign = db.execute(
            text("""
                SELECT campaign_id FROM capacity_reservations
                WHERE starts_at='2090-06-26 08:00:00-03'::timestamptz
            """)
        ).scalar_one()
    with TestClient(app, base_url=AURORA) as client:
        headers = login(client)
        user = ("aurora.localhost", client.cookies["__Host-grade"], headers["X-CSRF-Token"])
        result = prepare(user, campaign)
    csv.writer(sys.stdout).writerow([json.dumps(result, sort_keys=True)])


if __name__ == "__main__":
    main()
