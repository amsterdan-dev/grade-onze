"""Prefer the first actual refund confirmation visible at each UTC cutoff."""

from alembic import op
from sqlalchemy import text

revision = "0037_refund_day"
down_revision = "0036_payment_labs"

FIRST_NOTICE = "ORDER BY r.origin,r.movement_id,r.at"
FIRST_CONFIRMATION = "ORDER BY r.origin,r.movement_id,(r.action='refund_timeout'),r.at"


def replace_precedence(old: str, new: str) -> None:
    db = op.get_bind()
    definition = db.scalar(
        text("SELECT pg_get_functiondef('public.payment_reconciliation(uuid,date)'::regprocedure)")
    )
    if not definition or definition.count(old) != 1:
        raise RuntimeError("Unexpected payment reconciliation ordering")
    db.exec_driver_sql(definition.replace(old, new).replace("%", "%%"))


def upgrade() -> None:
    # The cutoff already excludes later deliveries. A timeout remains visible
    # until confirmation, and a replay must not shift an earlier confirmation.
    replace_precedence(FIRST_NOTICE, FIRST_CONFIRMATION)


def downgrade() -> None:
    replace_precedence(FIRST_CONFIRMATION, FIRST_NOTICE)
