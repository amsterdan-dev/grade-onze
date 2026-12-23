"""Append-only artwork revisions, scoped acceptances and original receipts."""

from alembic import op

revision = "0028_artwork"
down_revision = "0027_capacity"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE artwork_records(
            store_id uuid, campaign_id uuid, actor uuid, operation uuid,
            seq bigint GENERATED ALWAYS AS IDENTITY,
            happened_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            receipt jsonb NOT NULL, versions jsonb NOT NULL,
            PRIMARY KEY(store_id,actor,operation),
            UNIQUE(store_id,campaign_id,seq),
            FOREIGN KEY(store_id,actor,operation) REFERENCES campaign_commands,
            FOREIGN KEY(store_id,campaign_id) REFERENCES campaigns
        )
    """)
    for table in ("artwork_records",):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY in_store ON {table} TO grade_schema
            USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
            WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        """)
    op.execute("""
        CREATE FUNCTION artwork_read(shop uuid,campaign uuid,command uuid)
        RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid; result jsonb;
        BEGIN
            person:=public.require_campaign_actor(shop);
            IF NOT EXISTS (SELECT FROM public.campaigns c WHERE c.store_id=shop
                AND c.id=campaign AND c.captain=person) THEN
                PERFORM public.require_catalog_publisher(shop,person);
            END IF;
            IF command IS NULL THEN
                SELECT a.versions INTO result FROM public.artwork_records a
                    WHERE a.store_id=shop AND a.campaign_id=campaign ORDER BY seq DESC LIMIT 1;
            ELSE
                SELECT a.receipt INTO result FROM public.artwork_records a
                    WHERE a.store_id=shop AND a.campaign_id=campaign
                    AND a.actor=person AND a.operation=command;
            END IF;
            RETURN result;
        END $$
    """)
    op.execute("""
        CREATE FUNCTION artwork_record(shop uuid,campaign uuid,command uuid,
            receipt_data jsonb,versions_data jsonb)
        RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid; leader uuid;
        BEGIN
            person:=public.require_campaign_actor(shop);
            SELECT c.captain INTO leader FROM public.campaigns c
                WHERE c.store_id=shop AND c.id=campaign AND c.phase IN ('review','released')
                AND c.grid_revision=(receipt_data->>'grid_revision')::bigint FOR NO KEY UPDATE;
            IF NOT FOUND THEN RAISE check_violation; END IF;
            IF receipt_data->>'action'='publish' THEN
                PERFORM public.require_catalog_publisher(shop,person);
            ELSIF receipt_data->>'action' IS DISTINCT FROM 'approve' OR leader<>person
                THEN RAISE insufficient_privilege;
            END IF;
            INSERT INTO public.artwork_records(
                    store_id,campaign_id,actor,operation,receipt,versions)
                VALUES(shop,campaign,person,command,receipt_data,versions_data);
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION artwork_read(uuid,uuid,uuid) FROM PUBLIC")
    op.execute("REVOKE ALL ON FUNCTION artwork_record(uuid,uuid,uuid,jsonb,jsonb) FROM PUBLIC")


def downgrade() -> None:
    raise RuntimeError("Preserve as provas e as ordens. Use migração corretiva ou restauração.")
