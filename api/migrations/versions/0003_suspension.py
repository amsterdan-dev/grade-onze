"""Close access atomically with the suspension of the host."""

from alembic import op

revision = "0003_suspension"
down_revision = "0002_tasks"


def upgrade() -> None:
    op.execute("""
        ALTER TABLE store_hosts ADD COLUMN suspension_reason text,
        ADD CONSTRAINT suspension_requires_inactive_host CHECK (
            suspension_reason IS NULL
            OR (NOT active AND suspension_reason IN ('commercial','security'))
        )
    """)
    op.execute("""
        CREATE FUNCTION resolve_active_host(requested text) RETURNS uuid
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT store_id FROM public.store_hosts WHERE host=requested AND active FOR SHARE
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION resolve_active_host(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION resolve_active_host(text) TO grade_app")
    op.execute("""
        CREATE FUNCTION close_store_access() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp
        AS $$
        DECLARE
            prior_store text := coalesce(current_setting('app.store_id',true),'');
        BEGIN
            IF NEW.suspension_reason IS NULL THEN
                RAISE EXCEPTION 'Suspension reason required' USING ERRCODE='23514';
            END IF;
            PERFORM set_config('app.store_id', NEW.store_id::text, true);
            DELETE FROM public.sessions WHERE store_id=NEW.store_id;
            PERFORM set_config('app.store_id', prior_store, true);
            RETURN NEW;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION close_store_access() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER close_access_on_suspension AFTER UPDATE OF active ON store_hosts
        FOR EACH ROW WHEN (OLD.active AND NOT NEW.active)
        EXECUTE FUNCTION close_store_access()
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve a suspensão e as revogações. Reverta a aplicação.")
