"""A second notice for the same charge must describe the original movement."""

from alembic import op
from sqlalchemy import text

revision = "0041_movement_identity"
down_revision = "0040_art_authors"


def upgrade() -> None:
    # Keep the existing lock, permissions and stock handling in payment_simulate.
    # Only change the duplicate branch of the helper called under that lock.
    db = op.get_bind()
    source = db.scalar(
        text("SELECT pg_get_functiondef(CAST(:signature AS regprocedure))"),
        {"signature": "public.payment_charge_event(uuid,uuid,text,uuid,uuid,bigint)"},
    )
    before = """AND order_id=ord AND attempt_id=attempt AND action=verb) THEN
                    RETURN true;"""
    after = """AND order_id=ord AND attempt_id=attempt AND action=verb) THEN
                    RETURN EXISTS (
                        SELECT FROM public.payment_movements
                        WHERE store_id=shop AND order_id=ord AND attempt_id=attempt
                            AND action=verb AND movement_id=movement AND amount=value_cents
                    );"""
    if not source or source.count(before) != 1:
        raise RuntimeError("Unexpected definition of payment_charge_event")
    db.exec_driver_sql(source.replace(before, after).replace("%", "%%"))


def downgrade() -> None:
    raise RuntimeError("Use migração corretiva. Preserve os movimentos e os avisos.")
