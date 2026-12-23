from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from marketplace.bootstrap.database import database

pytestmark = pytest.mark.integration
schema = database("grade_schema", "MIGRATION_PASSWORD")


def test_checkout_has_no_authority_to_register_another_sandbox() -> None:
    for user, setting in (
        ("grade_app", "DB_PASSWORD"),
        ("grade_worker", "WORKER_PASSWORD"),
        ("grade_dispatch", "DISPATCH_PASSWORD"),
    ):
        engine = database(user, setting)
        try:
            with engine.connect() as db, pytest.raises(DBAPIError) as error:
                db.execute(
                    text("INSERT INTO payment_labs VALUES (:shop,'carga01.localhost')"),
                    {"shop": UUID(int=1)},
                )
            assert getattr(error.value.orig, "sqlstate", None) == "42501"
        finally:
            engine.dispose()


def test_lab_registry_is_empty_scoped_and_refuses_external_domains() -> None:
    with schema.connect() as db:
        db.execute(text("SELECT set_config('app.store_id',:shop,true)"), {"shop": str(UUID(int=1))})
        assert not db.scalar(text("SELECT count(*) FROM payment_labs"))
        db.execute(
            text("INSERT INTO payment_labs VALUES (:shop,'carga01.localhost')"),
            {"shop": UUID(int=1)},
        )
        assert db.scalar(text("SELECT count(*) FROM payment_labs")) == 1
        db.execute(text("SELECT set_config('app.store_id',:shop,true)"), {"shop": str(UUID(int=2))})
        assert not db.scalar(text("SELECT count(*) FROM payment_labs"))
        with pytest.raises(DBAPIError) as rejected:
            db.execute(
                text("INSERT INTO payment_labs VALUES (:shop,'carga01.localhost.example')"),
                {"shop": UUID(int=2)},
            )
        assert getattr(rejected.value.orig, "sqlstate", None) == "23514"


def test_dispatcher_sees_totals_without_retaining_another_tenant_scope() -> None:
    dispatch = database("grade_dispatch", "DISPATCH_PASSWORD")
    scope = str(UUID(int=1))
    with dispatch.begin() as db:
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": scope})
        row = db.execute(text("SELECT * FROM finance_health()")).one()
        assert tuple(row._mapping) == ("uncertain", "held")
        assert row.uncertain >= 0
        assert row.held >= 0
        assert db.scalar(text("SELECT current_setting('app.store_id')")) == scope
        assert not db.scalar(text("SELECT has_table_privilege('payment_outbox','SELECT')"))
    with schema.begin() as db:
        for role in ("grade_worker", "grade_app"):
            assert not db.scalar(
                text("SELECT has_function_privilege(:role,'finance_health()','EXECUTE')"),
                {"role": role},
            )
