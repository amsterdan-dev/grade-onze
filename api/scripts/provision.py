"""Only for ephemeral CI and a local PostgreSQL instance provisioned by Compose."""

import os
import sys
from uuid import UUID

import psycopg
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from psycopg import sql
from sqlalchemy import text

from marketplace.bootstrap.database import database


def prepare_roles() -> None:
    with psycopg.connect(
        host="db", dbname="grade", user="setup", password=os.environ["SETUP_PASSWORD"]
    ) as db:
        for role, env in (
            ("grade_schema", "MIGRATION_PASSWORD"),
            ("grade_app", "DB_PASSWORD"),
            ("grade_dispatch", "DISPATCH_PASSWORD"),
            ("grade_worker", "WORKER_PASSWORD"),
        ):
            if db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone() is None:
                db.execute(
                    sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                        sql.Identifier(role), sql.Literal(os.environ[env])
                    )
                )
        db.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        db.execute("GRANT CREATE, USAGE ON SCHEMA public TO grade_schema")
        db.execute("GRANT USAGE ON SCHEMA public TO grade_app,grade_dispatch,grade_worker")


def seed() -> None:
    hasher = PasswordHasher()
    with database("grade_schema", "MIGRATION_PASSWORD").begin() as db:
        for index, (host, name) in enumerate(
            (("aurora", "Aurora"), ("mare", "Maré"), ("suspensa", "Suspensa")), start=1
        ):
            store_id = UUID(int=index)
            db.execute(
                text("""
                INSERT INTO store_hosts(store_id,host,active)
                VALUES (:store,:host,:active) ON CONFLICT DO NOTHING
            """),
                {"store": store_id, "host": host + ".localhost", "active": host != "suspensa"},
            )
            db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(store_id)})
            db.execute(
                text("""
                INSERT INTO stores(store_id,name) VALUES (:id,:name) ON CONFLICT DO NOTHING
            """),
                {"id": store_id, "name": name},
            )
            db.execute(
                text("""
                INSERT INTO members(store_id,actor,email,password_hash,can_edit)
                VALUES (:id,:actor,'lia@example.test',:hash,:edit) ON CONFLICT DO NOTHING
            """),
                {
                    "id": store_id,
                    "actor": UUID(int=101),
                    "hash": hasher.hash(os.environ["DEMO_PASSWORD"]),
                    "edit": index == 1,
                },
            )


if __name__ == "__main__":
    if os.getenv("ENVIRONMENT") not in {"development", "test"}:
        raise SystemExit("Somente ambientes locais de desenvolvimento ou teste")
    match sys.argv[1:]:
        case []:
            prepare_roles()
            command.upgrade(Config("alembic.ini"), "head")
            seed()
        case ["previous"] if os.environ["ENVIRONMENT"] == "test":
            prepare_roles()
            command.upgrade(Config("alembic.ini"), "0001_platform")
            seed()
        case ["roles"]:
            prepare_roles()
        case ["seed"]:
            seed()
        case _:
            raise SystemExit("Operação inválida")
