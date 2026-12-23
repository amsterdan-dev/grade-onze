"""Sales and operating costs in one store snapshot. Persist only export receipts."""

from alembic import op

revision = "0038_reports"
down_revision = "0037_refund_day"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE sales_exports(
            store_id uuid,actor uuid,operation uuid,
            starts date NOT NULL,ends date NOT NULL CHECK(ends-starts BETWEEN 0 AND 30),
            cost_per_order_cents integer NOT NULL
                CHECK(cost_per_order_cents BETWEEN 0 AND 100000000),
            revision text NOT NULL CHECK(revision ~ '^[0-9a-f]{64}$'),
            row_count integer NOT NULL CHECK(row_count>=0),
            issued_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY(store_id,actor,operation),
            FOREIGN KEY(store_id,actor) REFERENCES settlement_operators
        )
    """)
    op.execute("ALTER TABLE sales_exports ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sales_exports FORCE ROW LEVEL SECURITY")
    scope = "store_id=nullif(current_setting('app.store_id',true),'')::uuid"
    op.execute(f"""
        CREATE POLICY read_own ON sales_exports FOR SELECT TO grade_schema USING ({scope})
    """)
    op.execute(f"""
        CREATE POLICY insert_own ON sales_exports FOR INSERT TO grade_schema WITH CHECK ({scope})
    """)
    op.execute("""
        CREATE FUNCTION sales_report(shop uuid,first_day date,last_day date,
            cost integer,command uuid,expected text) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp
        SET timezone='UTC' AS $$
        DECLARE person uuid; facts jsonb; tag text; since timestamptz; until_at timestamptz;
        BEGIN
            -- Even a replay must pass today's session and financial role checks.
            person:=public.settlement_actor(shop);
            IF first_day IS NULL OR last_day IS NULL OR cost IS NULL OR
                NOT isfinite(first_day) OR NOT isfinite(last_day) OR
                last_day-first_day NOT BETWEEN 0 AND 30 OR cost NOT BETWEEN 0 AND 100000000 OR
                (command IS NULL)<>(expected IS NULL) THEN RAISE check_violation; END IF;
            since:=first_day;
            until_at:=last_day+1;
            WITH touched AS (
                SELECT order_id FROM public.payment_movements WHERE store_id=shop
                    AND recorded_at>=since AND recorded_at<until_at
                UNION
                SELECT order_id FROM public.settlement_events WHERE store_id=shop
                    AND recorded_at>=since AND recorded_at<until_at
            ), accounts AS MATERIALIZED (
                -- Prior movements are needed for the opening commission balance.
                SELECT order_id,public.settlement_item(shop,order_id) item FROM touched t
                WHERE EXISTS(SELECT FROM public.direct_orders d
                    WHERE d.store_id=shop AND d.id=t.order_id)
                   OR EXISTS(SELECT FROM public.team_orders c
                    WHERE c.store_id=shop AND c.order_id=t.order_id)
            ), costs AS (
                SELECT campaign_id ref,'campaign' AS source,action,reason,happened_at,cents,seq
                FROM public.factory_events WHERE store_id=shop
                    AND happened_at>=since AND happened_at<until_at
                    AND action IN ('remake','reuse')
                UNION ALL
                SELECT ref,kind,receipt->>'action',receipt->>'reason',happened_at,
                    (receipt->>'cents')::bigint,revision
                FROM public.fulfillment_events WHERE store_id=shop
                    AND happened_at>=since AND happened_at<until_at
                    AND receipt->>'action' IN ('replace','exchange')
            ), production AS (
                SELECT f.campaign_id,f.id,r.starts_at+r.hours*interval '1 hour' AS due,
                    count(*) AS remaining
                FROM public.factory_orders f
                JOIN public.capacity_reservations r USING(store_id,campaign_id)
                CROSS JOIN LATERAL jsonb_array_elements(f.pieces) p
                WHERE f.store_id=shop AND NOT f.compensated
                    AND r.starts_at+r.hours*interval '1 hour'<=statement_timestamp()
                    AND p->>'state' IN ('pending','started','held')
                GROUP BY f.campaign_id,f.id,r.starts_at,r.hours
            )
            SELECT jsonb_build_object(
                'shop',shop,'start',first_day,'end',last_day,'cost',cost,
                'orders',coalesce((SELECT jsonb_agg(jsonb_build_object(
                    'order',order_id,'source',item->>'source','movements',item->'movements'
                ) ORDER BY order_id) FROM accounts WHERE item IS NOT NULL),'[]'::jsonb),
                'extras',coalesce((SELECT jsonb_agg(jsonb_build_object(
                    'reference',ref,'source',source,'action',action,'reason',reason,
                    'at',happened_at,'cost_cents',cents
                ) ORDER BY happened_at,source,ref,action,seq) FROM costs),'[]'::jsonb),
                'overdue',coalesce((SELECT jsonb_agg(jsonb_build_object(
                    'campaign_id',campaign_id,'order_id',id,'due_at',due,'remaining',remaining
                ) ORDER BY due,id) FROM production),'[]'::jsonb)
            ) INTO facts;
            tag:=encode(sha256(convert_to(facts::text,'UTF8')),'hex');
            IF command IS NOT NULL THEN
                IF expected IS DISTINCT FROM tag THEN RAISE check_violation; END IF;
                INSERT INTO public.sales_exports(store_id,actor,operation,starts,ends,
                    cost_per_order_cents,revision,row_count)
                VALUES(shop,person,command,first_day,last_day,cost,tag,
                    jsonb_array_length(facts->'orders')+jsonb_array_length(facts->'extras'))
                ON CONFLICT DO NOTHING;
                IF NOT FOUND AND NOT EXISTS(SELECT FROM public.sales_exports
                    WHERE store_id=shop AND actor=person AND operation=command
                    AND revision=tag) THEN RAISE check_violation; END IF;
            END IF;
            RETURN facts||jsonb_build_object('revision',tag);
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION sales_report(uuid,date,date,integer,uuid,text) FROM PUBLIC")
