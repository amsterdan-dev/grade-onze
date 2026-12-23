"""Read the state of the dispatcher without disclosing tenants, actors or work items."""

from alembic import op

revision = "0035_queue_health"
down_revision = "0034_case_payments"


def upgrade() -> None:
    op.execute("""
        CREATE INDEX held_platform_tasks ON platform_tasks(attempts) WHERE state='held'
    """)
    op.execute("""
        CREATE FUNCTION queue_health()
        RETURNS TABLE(age_seconds bigint, held bigint, exhausted bigint)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT greatest(0,floor(extract(epoch FROM now()-(
                SELECT min(due) FROM public.platform_tasks
                WHERE state IN ('pending','running')
            )))::bigint), count(*), count(*) FILTER (WHERE attempts>=3)
            FROM public.platform_tasks WHERE state='held'
        $$
    """)
    op.execute("""
        CREATE INDEX review_payment_outbox ON payment_outbox(store_id,state)
            WHERE state IN ('uncertain','held')
    """)
    op.execute("""
        CREATE FUNCTION finance_health()
        RETURNS TABLE(uncertain bigint, held bigint)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp
        AS $$
        DECLARE shop uuid; unclear bigint; stopped bigint;
            prior text:=current_setting('app.store_id',true);
        BEGIN
            uncertain:=0;
            held:=0;
            FOR shop IN SELECT store_id FROM public.store_hosts LOOP
                PERFORM set_config('app.store_id',shop::text,true);
                SELECT count(*) FILTER (WHERE state='uncertain'),
                    count(*) FILTER (WHERE state='held')
                    INTO unclear,stopped FROM public.payment_outbox
                    WHERE store_id=shop AND state IN ('uncertain','held');
                uncertain:=uncertain+unclear;
                held:=held+stopped;
            END LOOP;
            PERFORM set_config('app.store_id',coalesce(prior,''),true);
            RETURN NEXT;
        END $$;
    """)
    op.execute("REVOKE ALL ON FUNCTION finance_health() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION finance_health() TO grade_dispatch")
    op.execute("REVOKE ALL ON FUNCTION queue_health() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION queue_health() TO grade_dispatch")


def downgrade() -> None:
    op.execute("DROP FUNCTION finance_health()")
    op.execute("DROP INDEX review_payment_outbox")
    op.execute("DROP FUNCTION queue_health()")
    op.execute("DROP INDEX held_platform_tasks")
