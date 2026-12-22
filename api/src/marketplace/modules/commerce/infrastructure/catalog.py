from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Connection, text
from sqlalchemy.engine import RowMapping
from sqlalchemy.exc import DBAPIError

from ..application.catalog import CatalogDenied
from ..domain.catalog import Catalog, CatalogConflict, Change, Create, Entry, Record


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
    return Catalog(
        row["sku"],
        row["revision"],
        _entry(row, "published"),
        _entry(row, "draft"),
        tuple(row["sizes"]),
        row["held"],
    )


def _record(row: RowMapping) -> Record:
    if row["action"] == "create":
        entry = Entry(row["requested_name"], row["requested_cents"])
        return Record(Create(row["sku"], entry, tuple(row["sizes"])), _catalog(row))
    command = Change(row["action"], row["expected_revision"], _entry(row, "requested"))
    return Record(command, _catalog(row))


class CatalogRepository:
    def __init__(self, db: Connection, store_id: UUID) -> None:
        self.db = db
        self.store_id = store_id

    def page(self, actor: UUID, after: str | None, limit: int) -> list[Catalog]:
        with _catalog_errors():
            result = self.db.execute(
                text("SELECT * FROM catalog_listing_page(:store,:actor,:after,:limit)"),
                {"store": self.store_id, "actor": actor, "after": after, "limit": limit},
            )
            return [_catalog(row) for row in result.mappings()]

    def lock(self, actor: UUID, sku: str | None = None) -> Catalog:
        with _catalog_errors():
            result = self.db.execute(
                text(
                    "SELECT p.*,product_held(:store,:actor,p.sku) AS held "
                    "FROM lock_product(:store,:actor,coalesce(:sku,'ORLA-27')) p"
                ),
                {"store": self.store_id, "actor": actor, "sku": sku},
            )
            return _catalog(result.mappings().one())

    def find(self, actor: UUID, operation: UUID) -> Record | None:
        with _catalog_errors():
            result = self.db.execute(
                text("SELECT * FROM product_receipt(:store,:actor,:operation)"),
                {"store": self.store_id, "actor": actor, "operation": operation},
            )
            row = result.mappings().one_or_none()
            return None if row is None else _record(row)

    def create(self, actor: UUID, operation: UUID, command: Create) -> Catalog:
        draft = command.draft()
        self.save(actor, operation, Record(command, draft))
        return draft

    def save(self, actor: UUID, operation: UUID, record: Record) -> None:
        command = record.command
        entry = command.entry
        with _catalog_errors():
            result = self.db.execute(
                text("""
                    SELECT * FROM change_product(
                        :store,:actor,:operation,:sku,:action,:revision,:name,:unit_cents,
                        CAST(:sizes AS text[])
                    )
                """),
                {
                    "store": self.store_id,
                    "actor": actor,
                    "operation": operation,
                    "sku": record.result.sku,
                    "action": "create" if isinstance(command, Create) else command.action,
                    "revision": 0 if isinstance(command, Create) else command.revision,
                    "sizes": list(command.sizes) if isinstance(command, Create) else None,
                    "name": entry.name if entry else None,
                    "unit_cents": entry.unit_cents if entry else None,
                },
            )
            # A receipt must match both the reviewed command and the resulting state.
            if _record(result.mappings().one()) != record:
                raise CatalogConflict
