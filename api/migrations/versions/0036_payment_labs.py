"""Permit individually provisioned local fixtures. Keep the default scope unchanged."""

from alembic import op
from sqlalchemy import text

revision = "0036_payment_labs"
down_revision = "0035_queue_health"

DEFAULT = "h.host IN ('aurora.localhost','mare.localhost')"
REGISTERED = f"""({DEFAULT} OR EXISTS (
                SELECT FROM public.payment_labs l
                WHERE (l.store_id,l.host)=(h.store_id,h.host)))"""


def replace_guard(old: str, new: str) -> None:
    db = op.get_bind()
    original = db.scalar(
        text("SELECT pg_get_functiondef('public.payment_access(uuid,uuid,text)'::regprocedure)")
    )
    if not original or original.count(old) != 1:
        raise RuntimeError("Unexpected payment guard")
    db.exec_driver_sql(original.replace(old, new).replace("%", "%%"))


def upgrade() -> None:
    op.execute("""
        CREATE TABLE payment_labs (
            store_id uuid PRIMARY KEY REFERENCES stores,
            host text NOT NULL UNIQUE CHECK(host ~ '^carga(0[1-9]|10)[.]localhost$')
        )
    """)
    op.execute("ALTER TABLE payment_labs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE payment_labs FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY lab_scope ON payment_labs TO grade_schema
        USING(store_id=nullif(current_setting('app.store_id',true),'')::uuid)
    """)
    replace_guard(DEFAULT, REGISTERED)


def downgrade() -> None:
    replace_guard(REGISTERED, DEFAULT)
    op.execute("DROP TABLE payment_labs")
