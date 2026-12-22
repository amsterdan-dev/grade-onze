"""Bounded claims and private outputs. No rewrite of an existing table."""

from alembic import op

revision = "0002_tasks"
down_revision = "0001_platform"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE platform_tasks (
            store_id uuid NOT NULL REFERENCES store_hosts(store_id),
            id uuid NOT NULL DEFAULT gen_random_uuid(),
            kind text NOT NULL,
            actor uuid,
            reference uuid,
            state text NOT NULL DEFAULT 'pending'
                CHECK (state IN ('pending','running','done','revoked','held')),
            due timestamptz NOT NULL DEFAULT now(),
            holder uuid,
            generation bigint NOT NULL DEFAULT 0,
            lease_until timestamptz,
            attempts integer NOT NULL DEFAULT 0,
            PRIMARY KEY(store_id,id),
            CHECK ((state = 'running') = (holder IS NOT NULL AND lease_until IS NOT NULL))
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX one_cleanup_per_store ON platform_tasks(store_id)
            WHERE kind = 'cleanup'
    """)
    op.execute("""
        CREATE INDEX due_tasks ON platform_tasks(due,store_id,id)
            WHERE state IN ('pending','running')
    """)
    op.execute("""
        CREATE TABLE store_exports (
            store_id uuid NOT NULL,
            task_id uuid NOT NULL,
            actor uuid NOT NULL,
            document jsonb NOT NULL,
            expires_at timestamptz NOT NULL DEFAULT now()+interval '1 day',
            PRIMARY KEY(store_id,task_id),
            FOREIGN KEY(store_id,task_id) REFERENCES platform_tasks(store_id,id),
            FOREIGN KEY(store_id,actor) REFERENCES members(store_id,actor)
        )
    """)
    for table in ("platform_tasks", "store_exports"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    # Only the metadata queue is visible across stores to its non-runtime owner.
    op.execute("""
        CREATE POLICY scheduling ON platform_tasks TO grade_schema
        USING (true) WITH CHECK (true)
    """)
    op.execute("""
        CREATE POLICY task_execution ON platform_tasks TO grade_worker
        USING (
            store_id = nullif(current_setting('app.store_id',true),'')::uuid
            AND id = nullif(current_setting('app.task_id',true),'')::uuid
            AND holder = nullif(current_setting('app.holder',true),'')::uuid
            AND state = 'running' AND lease_until > clock_timestamp()
            AND generation = nullif(current_setting('app.generation',true),'')::bigint
        )
        WITH CHECK (false)
    """)
    op.execute("""
        CREATE POLICY export_request ON platform_tasks FOR INSERT TO grade_app
        WITH CHECK (
            store_id = nullif(current_setting('app.store_id',true),'')::uuid
            AND kind='export' AND actor IS NOT NULL AND reference IS NULL
            AND EXISTS (SELECT 1 FROM members m JOIN active_hosts a USING(store_id)
                        WHERE m.store_id=platform_tasks.store_id AND m.actor=platform_tasks.actor
                          AND m.can_edit)
        )
    """)
    op.execute("""
        CREATE POLICY private_exports ON store_exports TO grade_schema
        USING (store_id = nullif(current_setting('app.store_id',true),'')::uuid)
        WITH CHECK (store_id = nullif(current_setting('app.store_id',true),'')::uuid)
    """)
    op.execute("GRANT INSERT(store_id,id,kind,actor) ON platform_tasks TO grade_app")
    op.execute("""
        GRANT SELECT, UPDATE(state)
        ON platform_tasks TO grade_worker
    """)
    op.execute("""
        CREATE FUNCTION schedule_cleanups() RETURNS void
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            INSERT INTO public.platform_tasks(store_id,kind)
            SELECT store_id,'cleanup' FROM public.active_hosts
            ON CONFLICT DO NOTHING
        $$
    """)
    op.execute("""
        CREATE FUNCTION claim_task()
        RETURNS TABLE(store_id uuid, task_id uuid, holder uuid, generation bigint,
                      lease_until timestamptz)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            WITH abandoned AS (
                SELECT t.store_id,t.id FROM public.platform_tasks t
                WHERE t.state='running' AND t.lease_until<=now() AND t.attempts>=3
                ORDER BY t.lease_until,t.store_id,t.id LIMIT 100 FOR UPDATE SKIP LOCKED
            )
            UPDATE public.platform_tasks t
            SET state='held',holder=NULL,lease_until=NULL
            FROM abandoned a WHERE t.store_id=a.store_id AND t.id=a.id;
            RETURN QUERY
            WITH candidate AS (
                SELECT t.store_id,t.id FROM public.platform_tasks t
                WHERE (t.state='pending' AND t.due<=now())
                   OR (t.state='running' AND t.lease_until<=now() AND t.attempts<3)
                ORDER BY t.due,t.store_id,t.id LIMIT 1 FOR UPDATE SKIP LOCKED
            )
            UPDATE public.platform_tasks t
            SET state='running',generation=t.generation+1,attempts=t.attempts+1,
                holder=gen_random_uuid(),lease_until=clock_timestamp()+interval '30 seconds'
            FROM candidate c WHERE t.store_id=c.store_id AND t.id=c.id
            RETURNING t.store_id,t.id,t.holder,t.generation,t.lease_until;
        END $$
    """)
    op.execute("""
        CREATE FUNCTION process_local_task(expected text) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            tenant uuid := nullif(current_setting('app.store_id',true),'')::uuid;
            task public.platform_tasks%ROWTYPE;
        BEGIN
            SELECT * INTO task FROM public.platform_tasks
            WHERE store_id=tenant AND id=nullif(current_setting('app.task_id',true),'')::uuid
              AND holder=nullif(current_setting('app.holder',true),'')::uuid
              AND generation=nullif(current_setting('app.generation',true),'')::bigint
              AND kind=expected AND state='running' AND lease_until>clock_timestamp()
            FOR UPDATE;
            IF NOT FOUND THEN RETURN false; END IF;
            IF expected='cleanup' THEN
                DELETE FROM public.store_exports
                WHERE store_id=tenant AND expires_at<=now();
            END IF;
            PERFORM 1 FROM public.store_hosts WHERE store_id=tenant AND active FOR SHARE;
            IF NOT FOUND THEN RETURN false; END IF;
            IF expected='cleanup' THEN
                DELETE FROM public.sessions WHERE store_id=tenant AND token IN (
                    SELECT token FROM public.sessions WHERE store_id=tenant AND (
                        started <= now()-interval '8 hours'
                        OR last_seen <= now()-interval '30 minutes'
                    ) ORDER BY last_seen LIMIT 250 FOR UPDATE SKIP LOCKED
                );
                RETURN true;
            ELSIF expected='export' THEN
                PERFORM 1 FROM public.members WHERE store_id=tenant
                    AND actor=task.actor AND can_edit FOR SHARE;
                IF NOT FOUND THEN RETURN false; END IF;
                INSERT INTO public.store_exports(store_id,task_id,actor,document)
                SELECT tenant,task.id,task.actor,jsonb_build_object('name',name,'revision',revision)
                FROM public.stores WHERE store_id=tenant;
                RETURN FOUND;
            END IF;
            RETURN false;
        END $$
    """)
    op.execute("""
        CREATE FUNCTION finish_task(outcome text) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            UPDATE public.platform_tasks
            SET state=outcome,holder=NULL,lease_until=NULL,
                due=now()+interval '1 minute',attempts=0
            WHERE store_id=nullif(current_setting('app.store_id',true),'')::uuid
              AND id=nullif(current_setting('app.task_id',true),'')::uuid
              AND holder=nullif(current_setting('app.holder',true),'')::uuid
              AND generation=nullif(current_setting('app.generation',true),'')::bigint
              AND state='running' AND lease_until>clock_timestamp()
              AND (outcome='held' OR (outcome='pending' AND kind='cleanup')
                OR (outcome='done' AND kind IN ('export','reconcile'))
                OR (outcome='revoked' AND kind='export'));
            RETURN FOUND;
        END $$
    """)
    for function in (
        "schedule_cleanups()",
        "claim_task()",
        "process_local_task(text)",
        "finish_task(text)",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {function} FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION schedule_cleanups(),claim_task() TO grade_dispatch")
    op.execute("GRANT EXECUTE ON FUNCTION process_local_task(text) TO grade_worker")
    op.execute("GRANT EXECUTE ON FUNCTION finish_task(text) TO grade_worker")


def downgrade() -> None:
    raise RuntimeError("Preserve tarefas e recibos. Reverta o consumidor ou restaure o backup.")
