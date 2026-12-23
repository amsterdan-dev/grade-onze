"""Allow only an already audited central read to reach the same payment ledger."""

from alembic import op
from sqlalchemy import text

revision = "0034_case_payments"
down_revision = "0033_support"


def upgrade() -> None:
    # Preserve the installed implementation and grants. Fail closed on drift.
    # Only these four entry points get the order-specific alternative.
    for routine, scope, extra in (
        ("payment_read(uuid,uuid)", "'read'", "public.support_permit(shop,ord,false)"),
        (
            "payment_adjust(uuid,uuid,uuid,bigint,text,uuid,integer)",
            "'publisher'",
            "public.support_permit(shop,ord,true)",
        ),
        ("payment_retry(uuid,uuid,uuid)", "'publisher'", "public.support_permit(shop,ord,true)"),
        (
            "payment_simulate(uuid,uuid,text,uuid,uuid,uuid,uuid,bigint)",
            "purpose",
            "claim IS NOT NULL AND verb IN ('refund','fail_refund','refund_timeout','reconcile') "
            "AND public.support_permit(shop,ord,true)",
        ),
    ):
        db = op.get_bind()
        signature = "public." + routine
        original = db.scalar(
            text("SELECT pg_get_functiondef(CAST(:name AS regprocedure))"), {"name": signature}
        )
        guard = f"IF NOT public.payment_access(shop,person,{scope})"
        if not original or original.count(guard) != 1:
            raise RuntimeError("Unexpected guard for " + signature)
        db.exec_driver_sql(
            original.replace(guard, guard + " AND NOT (" + extra + ")").replace("%", "%%")
        )
