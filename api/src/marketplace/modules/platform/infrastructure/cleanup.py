from collections.abc import Callable
from uuid import UUID

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import SQLAlchemyError

from marketplace.observability import signals

from ..application.tasks import Lease, StaleLease, Task, handle

Reconcile = Callable[[Connection, UUID, UUID], bool]


class Dispatcher:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def health(self) -> None:
        try:
            with self.engine.begin() as db:
                db.execute(text("SET LOCAL statement_timeout = '1s'"))
                row = db.execute(text("SELECT * FROM queue_health()")).one()
                finance = db.execute(text("SELECT * FROM finance_health()")).one()
        except SQLAlchemyError:
            signals.send({"signal": "grade.queue.error"})
            return
        signals.send(
            {
                "signal": "grade.queue",
                "age_seconds": row.age_seconds,
                "held": row.held,
                "exhausted": row.exhausted,
            }
        )
        signals.send(
            {
                "signal": "grade.finance",
                "uncertain": finance.uncertain,
                "held": finance.held,
            }
        )

    def schedule(self) -> None:
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout = '5s'"))
            db.execute(text("SELECT schedule_cleanups()"))

    def claim(self) -> Lease | None:
        with self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout = '5s'"))
            row = db.execute(text("SELECT * FROM claim_task()")).one_or_none()
            if row is None:
                return None
            return Lease(row.store_id, row.task_id, row.holder, row.generation, row.lease_until)


def bind(db: Connection, lease: Lease) -> None:
    db.execute(
        text("""
        SELECT set_config('app.store_id',:store,true),
               set_config('app.task_id',:task,true),
               set_config('app.holder',:holder,true),
               set_config('app.generation',:generation,true)
        """),
        {
            "store": str(lease.store),
            "task": str(lease.task),
            "holder": str(lease.holder),
            "generation": str(lease.generation),
        },
    )


class Executor:
    def __init__(self, engine: Engine, reconcile: Reconcile | None = None) -> None:
        self.engine = engine
        self.reconcile = reconcile

    def run(self, lease: Lease) -> None:
        with signals.attempt("task", reference=lease.task) as attempt, self.engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout = '5s'"))
            bind(db, lease)
            row = db.execute(
                text("""
                SELECT kind,actor,reference FROM platform_tasks
                WHERE state='running' AND lease_until=:until AND lease_until>clock_timestamp()
                FOR UPDATE
                """),
                {"until": lease.until},
            ).one_or_none()
            if row is None:
                raise StaleLease
            task = Task(row.kind, row.actor, row.reference)
            outcome = handle(task, LocalActions(db, lease.store, self.reconcile))
            if outcome == "held":
                attempt.result = "held"
            elif outcome == "revoked":
                attempt.result = "refused"
            if not db.scalar(text("SELECT finish_task(:outcome)"), {"outcome": outcome}):
                raise StaleLease


class LocalActions:
    def __init__(self, db: Connection, store: UUID, reconcile: Reconcile | None) -> None:
        self.db = db
        self.store = store
        self.match = reconcile

    def purge(self) -> None:
        self.db.execute(text("SELECT process_local_task('cleanup')"))

    def export(self, actor: UUID) -> bool:
        # The restricted routine uses the persisted actor and locks their permission.
        return bool(self.db.scalar(text("SELECT process_local_task('export')")))

    def reconcile(self, reference: UUID) -> bool:
        return self.match is not None and self.match(self.db, self.store, reference)
