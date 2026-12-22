"""Read one UTC business day of the local provider without dispatching jobs."""

import argparse
import os
from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from marketplace.bootstrap.database import database
from marketplace.modules.payments.public import FinanceConflict, daily_report

STORES = {"aurora.localhost": UUID(int=1), "mare.localhost": UUID(int=2)}
ISSUES = {
    "missing_order": "recebimento sem pedido conciliado",
    "capture_mismatch": "recebimento divergente",
    "refund_mismatch": "devolução divergente",
    "missing_payout": "repasse ausente",
    "payout_mismatch": "repasse divergente",
    "movement_mismatch": "movimento sem correspondência exata",
    "excess": "excedente ainda devido",
    "dispute": "contestação em aberto",
}


def money(cents: int) -> str:
    whole, part = divmod(abs(cents), 100)
    sign = "-" if cents < 0 else ""
    return f"R$ {sign}{whole},{part:02d}"


def main() -> None:
    if os.getenv("ENVIRONMENT") not in {"test", "development"} or not os.getenv("WORKER_PASSWORD"):
        raise SystemExit("A conciliação exige o ambiente local preparado por ./dev up.")
    parser = argparse.ArgumentParser(description="Conferir os movimentos simulados por loja e dia.")
    parser.add_argument("loja", choices=STORES)
    parser.add_argument("dia", nargs="?", type=date.fromisoformat, default=datetime.now(UTC).date())
    args = parser.parse_args()
    engine = database("grade_worker", "WORKER_PASSWORD")
    try:
        with engine.begin() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            report = daily_report(db, STORES[args.loja], args.dia)
    except SQLAlchemyError, FinanceConflict:
        raise SystemExit("Conciliação indisponível. Confira a conexão e as migrações.") from None
    finally:
        engine.dispose()
    print(f"Conciliação simulada · {args.loja} · {report.day} UTC · {report.currency}")
    print(f"Pedidos com movimento no dia · {report.orders}")
    print(f"Recebido · {money(report.captured_cents)}")
    print(f"Devolvido · {money(report.refunded_cents)}")
    print(f"Comissão líquida · {money(report.commission_cents)}")
    print(f"Parcela da loja · {money(report.seller_cents)}")
    print(f"Pendências · {len(report.cases)}")
    for case in report.cases:
        print(f"{case.owner} · pedido {case.order} · {ISSUES[case.reason]}")


if __name__ == "__main__":
    main()
