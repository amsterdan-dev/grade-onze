import os
from collections.abc import Iterator
from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from marketplace.bootstrap.database import database
from marketplace.modules.platform.application.tasks import StaleLease
from marketplace.modules.platform.infrastructure.cleanup import Dispatcher, Executor, bind

pytestmark = pytest.mark.integration
aurora, mare, actor = UUID(int=1), UUID(int=2), UUID(int=101)
schema = database("grade_schema", "MIGRATION_PASSWORD")
application = database("grade_app", "DB_PASSWORD")
dispatch = database("grade_dispatch", "DISPATCH_PASSWORD")
worker = database("grade_worker", "WORKER_PASSWORD")
queue = Dispatcher(dispatch)


@pytest.fixture(autouse=True)
def isolated_queue() -> Iterator[None]:
    # A failure mid-lease must not hand the next test a previous request.
    assert os.environ["ENVIRONMENT"] == "test"
    with schema.begin() as db:
        before = set(db.scalars(text("SELECT id FROM platform_tasks")))
    yield
    with schema.begin() as db:
        for key in set(db.scalars(text("SELECT id FROM platform_tasks"))) - before:
            db.execute(
                text("""
                    UPDATE platform_tasks SET state='held',holder=NULL,lease_until=NULL
                    WHERE id=:key AND state IN ('pending','running')
                """),
                {"key": key},
            )


def context(db: Connection, store: UUID) -> None:
    db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(store)})


def request_export() -> UUID:
    key = uuid4()
    with application.begin() as db:
        context(db, aurora)
        db.execute(
            text("""
            INSERT INTO platform_tasks(store_id,id,kind,actor)
            VALUES (:store,:id,'export',:actor)
            """),
            {"store": aurora, "id": key, "actor": actor},
        )
    return key


def test_dispatch_cannot_read_private_content_or_forge_an_obligation() -> None:
    for table in ("members", "sessions", "platform_tasks", "store_exports"):
        with dispatch.begin() as db:
            with pytest.raises(DBAPIError) as denied:
                db.execute(text(f"SELECT * FROM {table}"))
            assert getattr(denied.value.orig, "sqlstate", None) == "42501"
    for store, kind in ((mare, "export"), (aurora, "reconcile")):
        with application.begin() as db:
            context(db, aurora)
            with pytest.raises(DBAPIError) as denied:
                db.execute(
                    text("""
                    INSERT INTO platform_tasks(store_id,kind,actor)
                    VALUES (:store,:kind,:actor)
                    """),
                    {"store": store, "kind": kind, "actor": actor},
                )
            assert getattr(denied.value.orig, "sqlstate", None) == "42501"


def test_revocation_after_request_with_an_independent_platform_obligation() -> None:
    export = request_export()
    sale = uuid4()
    with schema.begin() as db:
        context(db, aurora)
        db.execute(text("UPDATE members SET can_edit=false WHERE actor=:id"), {"id": actor})
        db.execute(
            text("""
            INSERT INTO platform_tasks(store_id,kind,reference)
            VALUES (:store,'reconcile',:ref)
            """),
            {"store": mare, "ref": sale},
        )
    ledger: list[tuple[UUID, UUID]] = []

    def reconcile(db: Connection, store: UUID, ref: UUID) -> bool:
        assert db.scalar(text("SELECT current_setting('app.store_id')")) == str(store)
        ledger.append((store, ref))
        return True

    try:
        a, b = queue.claim(), queue.claim()
        assert a is not None
        assert b is not None
        assert a.store == aurora
        assert b.store == mare
        assert a.task == export
        assert queue.claim() is None
        with worker.connect() as db:
            for lease in (a, b, a):
                with db.begin():
                    assert db.scalar(text("SELECT count(*) FROM platform_tasks")) == 0
                    bind(db, lease)
                    assert db.scalars(text("SELECT store_id FROM platform_tasks")).all() == [
                        lease.store
                    ]
                    if lease == a:
                        db.rollback()
            assert db.scalar(text("SELECT count(*) FROM platform_tasks")) == 0
        execution = Executor(worker, reconcile)
        with pytest.raises(StaleLease):
            execution.run(replace(a, store=mare))
        execution.run(a)
        execution.run(b)
        assert ledger == [(mare, sale)]
        with schema.begin() as db:
            context(db, aurora)
            assert (
                db.scalar(
                    text("SELECT count(*) FROM store_exports WHERE task_id=:id"), {"id": export}
                )
                == 0
            )
            assert (
                db.scalar(text("SELECT state FROM platform_tasks WHERE id=:id"), {"id": export})
                == "revoked"
            )
    finally:
        with schema.begin() as db:
            context(db, aurora)
            db.execute(text("UPDATE members SET can_edit=true WHERE actor=:id"), {"id": actor})


def test_expired_generation_cannot_write_or_finish_twice() -> None:
    key = request_export()
    old = queue.claim()
    assert old is not None
    with schema.begin() as db:
        db.execute(
            text("UPDATE platform_tasks SET lease_until=now()-interval '1s' WHERE id=:id"),
            {"id": key},
        )
    with worker.begin() as db:
        bind(db, old)
        assert db.scalar(text("SELECT count(*) FROM platform_tasks")) == 0
    new = queue.claim()
    assert new is not None
    assert new.generation == old.generation + 1
    assert new.holder != old.holder
    executor = Executor(worker)
    with pytest.raises(StaleLease):
        executor.run(old)
    executor.run(new)
    with pytest.raises(StaleLease):
        executor.run(new)
    with schema.begin() as db:
        context(db, mare)
        assert db.scalar(text("SELECT count(*) FROM store_exports")) == 0
        context(db, aurora)
        assert (
            db.scalar(text("SELECT count(*) FROM store_exports WHERE task_id=:id"), {"id": key})
            == 1
        )


def test_repeated_abandonment_is_quarantined() -> None:
    key = request_export()
    for _ in range(3):
        lease = queue.claim()
        assert lease is not None
        assert lease.task == key
        with schema.begin() as db:
            db.execute(
                text("UPDATE platform_tasks SET lease_until=now()-interval '1s' WHERE id=:id"),
                {"id": key},
            )
    assert queue.claim() is None
    with schema.begin() as db:
        assert (
            db.scalar(text("SELECT state FROM platform_tasks WHERE id=:id"), {"id": key}) == "held"
        )


def test_locked_task_is_skipped_and_unknown_source_is_held() -> None:
    key = request_export()
    with schema.begin() as db:
        db.execute(
            text("INSERT INTO platform_tasks(store_id,kind) VALUES (:store,'export')"),
            {"store": mare},
        )
    with schema.begin() as db:
        db.execute(text("SELECT id FROM platform_tasks WHERE id=:id FOR UPDATE"), {"id": key})
        unexplained = queue.claim()
        assert unexplained is not None
        assert unexplained.store == mare
        Executor(worker).run(unexplained)
        assert (
            db.scalar(
                text("SELECT state FROM platform_tasks WHERE id=:id"), {"id": unexplained.task}
            )
            == "held"
        )
    lease = queue.claim()
    assert lease is not None
    assert lease.task == key
    with worker.begin() as db:
        bind(db, lease)
        with pytest.raises(DBAPIError) as denied:
            db.execute(text("UPDATE platform_tasks SET state='done'"))
        assert getattr(denied.value.orig, "sqlstate", None) == "42501"
    Executor(worker).run(lease)


def test_expired_last_attempt_cannot_block_another_store() -> None:
    first = request_export()
    with schema.begin() as db:
        db.execute(
            text("""
                UPDATE platform_tasks SET state='running', attempts=3, holder=gen_random_uuid(),
                       lease_until=now()-interval '1s' WHERE id=:id
            """),
            {"id": first},
        )
        db.execute(
            text("INSERT INTO platform_tasks(store_id,kind) VALUES (:store,'export')"),
            {"store": mare},
        )
    with schema.begin() as db:
        db.execute(text("SELECT id FROM platform_tasks WHERE id=:id FOR UPDATE"), {"id": first})
        second = queue.claim()
        assert second is not None
        assert second.store == mare
    Executor(worker).run(second)
    assert queue.claim() is None
    with schema.begin() as db:
        assert (
            db.scalar(text("SELECT state FROM platform_tasks WHERE id=:id"), {"id": first})
            == "held"
        )


def test_role_return_does_not_authorize_an_old_export() -> None:
    key = request_export()
    lease = queue.claim()
    assert lease is not None
    assert lease.task == key
    with schema.begin() as db:
        context(db, aurora)
        for can_edit in (False, True):
            db.execute(
                text("UPDATE members SET can_edit=:flag WHERE actor=:id"),
                {"flag": can_edit, "id": actor},
            )
    Executor(worker).run(lease)
    with schema.begin() as db:
        context(db, aurora)
        assert (
            db.scalar(text("SELECT state FROM platform_tasks WHERE id=:id"), {"id": key})
            == "revoked"
        )
        assert not db.scalar(
            text("SELECT EXISTS(SELECT FROM store_exports WHERE task_id=:id)"), {"id": key}
        )


def test_dispatch_health_only_discloses_aggregate_backlog() -> None:
    item = request_export()
    with schema.begin() as db:
        db.execute(
            text("UPDATE platform_tasks SET due=now()-interval '3 minutes' WHERE id=:id"),
            {"id": item},
        )
    with dispatch.begin() as db:
        row = db.execute(text("SELECT * FROM queue_health()")).one()
        assert tuple(row._mapping) == ("age_seconds", "held", "exhausted")
        assert row.age_seconds >= 180
    with schema.begin() as db:
        db.execute(
            text("UPDATE platform_tasks SET state='held',attempts=3 WHERE id=:id"), {"id": item}
        )
    with dispatch.begin() as db:
        row = db.execute(text("SELECT * FROM queue_health()")).one()
        assert row.held >= 1
        assert row.exhausted >= 1
    for role in (application, worker):
        with role.begin() as db, pytest.raises(DBAPIError) as denial:
            db.execute(text("SELECT * FROM queue_health()"))
        assert getattr(denial.value.orig, "sqlstate", None) == "42501"
