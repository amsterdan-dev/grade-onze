"""Provision and verify only the private, disposable HTTP rehearsal."""

import os
import sys
from uuid import UUID

from argon2 import PasswordHasher
from provision import grant_checkout, prepare_roles, select_shop
from sqlalchemy import text

from marketplace.bootstrap.database import database
from marketplace.bootstrap.migrate import upgrade


def seed() -> None:
    prepare_roles()
    upgrade()
    proof = PasswordHasher().hash(os.environ["DEMO_PASSWORD"])
    with database("grade_schema", "MIGRATION_PASSWORD").begin() as db:
        if db.scalar(text("SELECT count(*) FROM store_hosts")):
            raise RuntimeError("O ensaio requer um banco vazio")
        grant_checkout(db)
        db.execute(
            text("""
            GRANT EXECUTE ON FUNCTION demo_product(uuid,uuid),
                authorize_demo_buyer(uuid,uuid) TO grade_app
        """)
        )
        for shop in range(1, 11):
            sid = UUID(int=shop)
            shared = {"id": sid, "n": shop}
            select_shop(db, sid)
            db.execute(
                text("""
                INSERT INTO store_hosts(store_id,host,active) VALUES(:id,:host,true)
            """),
                shared | {"host": f"carga{shop:02}.localhost"},
            )
            db.execute(
                text("INSERT INTO stores(store_id,name) VALUES(:id,:name)"),
                shared | {"name": f"Carga {shop:02}"},
            )
            db.execute(
                text("""
                INSERT INTO payment_labs(store_id,host)
                    SELECT store_id,host FROM store_hosts WHERE store_id=:id
            """),
                shared,
            )
            db.execute(
                text("""
                WITH people AS (
                    INSERT INTO members(store_id,actor,email,password_hash)
                    SELECT :id,gen_random_uuid(),'p'||i||'@example.test',:proof
                    FROM generate_series(0,9) i RETURNING store_id,actor)
                INSERT INTO demo_buyers(store_id,actor) SELECT * FROM people
            """),
                shared | {"proof": proof},
            )
            db.execute(
                text("""
                WITH offers AS (
                    INSERT INTO demo_offers(store_id,id,sku,name,unit_cents)
                    SELECT :id,gen_random_uuid(),'TEN-'||lpad(cast(:n AS text),2,'0')
                        ||'-'||lpad(i::text,4,'0'),'Camisa '||i,10000+i
                    FROM generate_series(1,1000) i RETURNING store_id,id)
                INSERT INTO catalog_items(store_id,offer_id) SELECT * FROM offers
            """),
                shared,
            )
        for table in ("demo_offers", "catalog_items", "members", "demo_buyers"):
            db.execute(text("ANALYZE " + table))
    print("10 lojas e 10.000 SKUs de catálogo preparados")


def audit(expected: int) -> None:
    total = 0
    with database("grade_schema", "MIGRATION_PASSWORD").begin() as db:
        for index in range(1, 11):
            select_shop(db, UUID(int=index))
            counts = db.execute(
                text("""
                SELECT (SELECT count(*) FROM direct_orders),
                  (SELECT count(DISTINCT intent) FROM direct_orders),
                  (SELECT count(*) FROM payment_orders),
                  (SELECT count(*) FROM payment_attempts),
                  (SELECT count(*) FROM payment_outbox),
                  (SELECT count(*) FROM stock_allocations),
                  (SELECT count(*) FROM direct_operations WHERE verb='checkout'),
                  (SELECT count(DISTINCT d.id) FROM direct_orders d
                    JOIN payment_orders p
                      ON d.store_id=p.store_id AND d.id=p.order_id AND d.actor=p.actor
                    JOIN payment_attempts t ON t.store_id=p.store_id AND t.order_id=p.order_id
                    JOIN payment_outbox b ON b.store_id=p.store_id AND b.order_id=p.order_id
                      AND b.attempt_id=t.id
                    JOIN stock_allocations a ON a.store_id=p.store_id AND a.order_id=p.order_id
                    WHERE p.total_cents=(d.details->>'total_cents')::bigint AND a.quantity=1)
            """)
            ).one()
            if counts[0] < 10 or len(set(counts)) != 1:
                raise RuntimeError("Divergência entre pedidos, reservas e cobranças")
            total += counts[0]
    if total != expected:
        raise RuntimeError("A quantidade de recibos difere do banco")
    print(f"Conferência do PostgreSQL · {total} pedidos distintos com reserva e cobrança única")


if __name__ == "__main__":
    if (
        os.environ.get("GRADE_LOAD") != "isolated"
        or os.environ.get("ENVIRONMENT") != "test"
        or os.getenv("DB_HOST", "db") != "db"
        or os.getenv("DB_NAME", "grade") != "grade"
    ):
        raise SystemExit("Somente o laboratório de carga")
    if len(sys.argv) == 3 and sys.argv[1] == "audit":
        audit(int(sys.argv[2]))
    elif not sys.argv[1:]:
        seed()
    else:
        raise SystemExit(2)
