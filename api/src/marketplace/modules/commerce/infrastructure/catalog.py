from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, text
from sqlalchemy.engine import RowMapping
from sqlalchemy.exc import DBAPIError

from ..application.catalog import CatalogDenied
from ..domain.catalog import Catalog, CatalogConflict, Change, Entry, Record


@contextmanager
def _catalog_errors() -> Iterator[None]:
    try:
        yield
    except DBAPIError as error:
        diagnostic = getattr(error.orig, "diag", None)
        state = getattr(error.orig, "sqlstate", None)
        constraint = getattr(diagnostic, "constraint_name", None)
        if (state, constraint) == ("42501", "catalog_access"):
            raise CatalogDenied from error
        if (state, constraint) == ("23514", "catalog_conflict"):
            raise CatalogConflict from error
        raise


def _entry(row: RowMapping, prefix: str) -> Entry | None:
    label = row[f"{prefix}_name"]
    return None if label is None else Entry(label, row[f"{prefix}_cents"])


def _catalog(row: RowMapping) -> Catalog:
    return Catalog(row["sku"], row["revision"], _entry(row, "published"), _entry(row, "draft"))


def _record(row: RowMapping) -> Record:
    command = Change(row["action"], row["expected_revision"], _entry(row, "requested"))
    return Record(command, _catalog(row))


class CatalogRepository:
    def __init__(self, db: Connection, store_id: UUID) -> None:
        self.db = db
        self.store_id = store_id

    def lock(self, actor: UUID) -> Catalog:
        with _catalog_errors():
            result = self.db.execute(
                text("SELECT * FROM lock_catalog(:store,:actor)"),
                {"store": self.store_id, "actor": actor},
            )
            return _catalog(result.mappings().one())

    def find(self, actor: UUID, operation: UUID) -> Record | None:
        with _catalog_errors():
            result = self.db.execute(
                text("SELECT * FROM catalog_receipt(:store,:actor,:operation)"),
                {"store": self.store_id, "actor": actor, "operation": operation},
            )
            row = result.mappings().one_or_none()
            return None if row is None else _record(row)

    def save(self, actor: UUID, operation: UUID, record: Record) -> None:
        command = record.command
        entry = command.entry
        with _catalog_errors():
            result = self.db.execute(
                text("""
                    SELECT * FROM change_catalog(
                        :store,:actor,:operation,:action,:revision,:name,:unit_cents
                    )
                """),
                {
                    "store": self.store_id,
                    "actor": actor,
                    "operation": operation,
                    "action": command.action,
                    "revision": command.revision,
                    "name": entry.name if entry else None,
                    "unit_cents": entry.unit_cents if entry else None,
                },
            )
            # A receipt must match both the reviewed command and the resulting state.
            if _record(result.mappings().one()) != record:
                raise CatalogConflict
