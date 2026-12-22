"""Scope session lifetime and delegated work to a store membership."""

from alembic import op

revision = "0004_membership"
down_revision = "0003_suspension"


def upgrade() -> None:
    op.execute("""
        ALTER TABLE members
            ADD COLUMN active boolean NOT NULL DEFAULT true,
            ADD COLUMN access_revision bigint NOT NULL DEFAULT 1 CHECK (access_revision > 0),
            ADD CONSTRAINT inactive_cannot_edit CHECK (active OR NOT can_edit)
    """)
    op.execute("""
        CREATE POLICY active_members ON members AS RESTRICTIVE FOR SELECT TO grade_app
        USING (active)
    """)
    op.execute("""
        CREATE POLICY active_login ON sessions AS RESTRICTIVE FOR INSERT TO grade_app
        WITH CHECK (EXISTS (
            SELECT 1 FROM members m
            WHERE m.store_id=sessions.store_id AND m.actor=sessions.actor AND m.active
        ))
    """)
    op.execute("""
        CREATE FUNCTION login_candidate(requested text) RETURNS TABLE(actor uuid,password_hash text)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT m.actor,m.password_hash FROM public.members m
            WHERE m.store_id=nullif(current_setting('app.store_id',true),'')::uuid
              AND m.email=requested AND m.active
            FOR SHARE
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION login_candidate(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION login_candidate(text) TO grade_app")
    op.execute("""
        CREATE FUNCTION rotate_membership() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            IF (NEW.active, NEW.can_edit, NEW.email, NEW.password_hash)
                IS DISTINCT FROM (OLD.active, OLD.can_edit, OLD.email, OLD.password_hash) THEN
                NEW.access_revision := OLD.access_revision + 1;
                DELETE FROM public.sessions WHERE store_id=OLD.store_id AND actor=OLD.actor;
            ELSE
                NEW.access_revision := OLD.access_revision;
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION rotate_membership() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER membership_changed BEFORE UPDATE ON members
        FOR EACH ROW EXECUTE FUNCTION rotate_membership()
    """)
    op.execute("ALTER TABLE platform_tasks ADD COLUMN delegated_revision bigint")
    # No proof of the authority used to request an existing, unfinished export.
    op.execute("""
        UPDATE platform_tasks SET state='held',holder=NULL,lease_until=NULL
        WHERE kind='export' AND state IN ('pending','running')
    """)
    op.execute("""
        CREATE FUNCTION stamp_delegation() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            SELECT m.access_revision INTO NEW.delegated_revision
            FROM public.members m WHERE m.store_id=NEW.store_id AND m.actor=NEW.actor
                AND m.active AND m.can_edit FOR SHARE;
            RETURN NEW;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION stamp_delegation() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER stamp_export BEFORE INSERT ON platform_tasks
        FOR EACH ROW WHEN (NEW.kind='export') EXECUTE FUNCTION stamp_delegation()
    """)
    op.execute("""
        CREATE FUNCTION check_delegation() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            -- process_local_task locks the task and the member before this insert.
            IF EXISTS (
                SELECT 1 FROM public.members m
                JOIN public.platform_tasks t ON t.store_id=m.store_id AND t.actor=m.actor
                WHERE m.store_id=NEW.store_id AND m.actor=NEW.actor AND t.id=NEW.task_id
                AND m.active AND m.can_edit AND m.access_revision=t.delegated_revision
                AND t.kind='export' AND t.state='running'
            ) THEN
                RETURN NEW;
            END IF;
            RETURN NULL;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION check_delegation() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER check_export BEFORE INSERT ON store_exports
        FOR EACH ROW EXECUTE FUNCTION check_delegation()
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve revogações e delegações. Use uma migração corretiva.")
