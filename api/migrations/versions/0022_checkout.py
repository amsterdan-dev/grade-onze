"""Persist each accepted review once. Keep commands distinct from sale identities."""

from alembic import op

revision = "0022_checkout"
down_revision = "0021_payments"


def upgrade() -> None:
    tables()
    access()
    place()
    receipts()
    adjust()


def tables() -> None:
    op.execute("""
        CREATE TABLE direct_orders(
            store_id uuid NOT NULL REFERENCES store_hosts,
            id uuid NOT NULL,
            actor uuid NOT NULL,
            intent uuid NOT NULL,
            revision bigint NOT NULL CHECK(revision>0),
            created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
            expires_at timestamptz NOT NULL DEFAULT statement_timestamp()+interval '15 minutes',
            details jsonb NOT NULL,
            PRIMARY KEY(store_id,id),
            UNIQUE(store_id,actor,intent),
            CHECK(jsonb_array_length(details->'lines') BETWEEN 1 AND 20),
            CHECK((details->>'total_cents')::bigint>0),
            CHECK(created_at < expires_at)
        )
    """)
    op.execute("CREATE INDEX direct_history ON direct_orders(store_id,actor,created_at,id)")
    op.execute("CREATE INDEX sales_history ON direct_orders(store_id,created_at,id)")
    op.execute("""
        CREATE TABLE direct_operations(
            store_id uuid NOT NULL,
            actor uuid NOT NULL,
            verb text NOT NULL CHECK(verb IN ('checkout','adjust','event')),
            operation uuid NOT NULL,
            payload jsonb NOT NULL,
            order_id uuid NOT NULL,
            PRIMARY KEY(store_id,actor,verb,operation),
            FOREIGN KEY(store_id,order_id) REFERENCES direct_orders(store_id,id)
        )
    """)
    op.execute("""
        CREATE TABLE direct_cancellations(
            store_id uuid NOT NULL, order_id uuid NOT NULL, line_id uuid NOT NULL,
            quantity integer NOT NULL CHECK(quantity>0),
            operation uuid NOT NULL,
            PRIMARY KEY(store_id,order_id,operation),
            FOREIGN KEY(store_id,order_id) REFERENCES direct_orders(store_id,id)
        )
    """)
    for table in ("direct_orders", "direct_operations", "direct_cancellations"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY in_store ON {table} TO grade_schema
            USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
            WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        """)


def access() -> None:
    op.execute("""
        CREATE FUNCTION require_order_access(shop uuid,person uuid,office boolean) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            IF shop IS DISTINCT FROM nullif(current_setting('app.store_id',true),'')::uuid
              OR person IS NULL OR office IS NULL THEN
                RAISE insufficient_privilege;
            END IF;
            IF office THEN
                PERFORM public.require_catalog_publisher(shop,person);
            ELSIF NOT public.authorize_demo_buyer(shop,person) THEN
                RAISE insufficient_privilege;
            END IF;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION require_order_access(uuid,uuid,boolean) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION order_operation(shop uuid,person uuid,office boolean,action text,
                command uuid,body jsonb) RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE prior public.direct_operations%ROWTYPE;
        BEGIN
            PERFORM public.require_order_access(shop,person,office);
            -- Protect even a missing record until the caller stores the result or rolls back.
            PERFORM pg_advisory_xact_lock(hashtextextended(shop::text||person::text||
                action||command::text,0));
            SELECT * INTO prior FROM public.direct_operations
            WHERE store_id=shop AND actor=person AND verb=action AND operation=command;
            IF NOT FOUND THEN RETURN NULL; END IF;
            IF prior.payload IS DISTINCT FROM body THEN
                RAISE EXCEPTION 'Operation mismatch' USING ERRCODE='23514';
            END IF;
            RETURN prior.order_id;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION order_operation(uuid,uuid,boolean,text,uuid,jsonb) FROM PUBLIC
    """)
    op.execute("""
        CREATE FUNCTION order_record(shop uuid,person uuid,office boolean,action text,
                command uuid,body jsonb,ord uuid) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM public.require_order_access(shop,person,office);
            IF NOT EXISTS(SELECT FROM public.direct_orders WHERE store_id=shop
                AND id=ord AND (office OR actor=person)) THEN RAISE insufficient_privilege;
            END IF;
            INSERT INTO public.direct_operations VALUES(shop,person,action,command,body,ord);
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION order_record(uuid,uuid,boolean,text,uuid,jsonb,uuid) FROM PUBLIC
    """)


def place() -> None:
    op.execute("""
        CREATE FUNCTION create_direct_order(shop uuid,person uuid,ord uuid,accepted uuid,
            expected bigint,document jsonb,deadline timestamptz) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM public.require_order_access(shop,person,false);
            IF deadline<=clock_timestamp() OR NOT EXISTS(
                SELECT FROM public.carts WHERE store_id=shop AND actor=person
                    AND revision=expected+1 AND lines='[]'::jsonb
            ) THEN
                RAISE EXCEPTION 'Review expired' USING ERRCODE='23514';
            END IF;
            INSERT INTO public.direct_orders(store_id,id,actor,intent,revision,details)
            VALUES(shop,ord,person,accepted,expected,document);
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION create_direct_order(uuid,uuid,uuid,uuid,bigint,jsonb,timestamptz)
        FROM PUBLIC
    """)


def receipts() -> None:
    op.execute("""
        CREATE FUNCTION stock_state(shop uuid,ord uuid) RETURNS text
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT 'reserved'::text
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION stock_state(uuid,uuid) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION order_page(shop uuid,person uuid,office boolean,requested uuid,
            accepted uuid,boundary uuid,writing boolean) RETURNS SETOF jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE cutoff public.direct_orders%ROWTYPE;
        BEGIN
            PERFORM public.require_order_access(shop,person,office);
            IF boundary IS NOT NULL THEN
                SELECT * INTO cutoff FROM public.direct_orders o
                WHERE o.store_id=shop AND o.id=boundary AND (office OR o.actor=person);
                IF NOT FOUND THEN RETURN; END IF;
            END IF;
            IF writing THEN
                PERFORM FROM public.direct_orders o
                WHERE o.store_id=shop AND o.id=requested AND (office OR o.actor=person)
                FOR NO KEY UPDATE;
                IF NOT FOUND THEN RETURN; END IF;
            END IF;
            RETURN QUERY SELECT o.details||jsonb_build_object(
                'id',o.id,'intent',o.intent,'revision',o.revision,
                'placed_at',o.created_at,'expires_at',o.expires_at,
                'reservation',public.stock_state(shop,o.id),
                'lines',(SELECT jsonb_agg(item||jsonb_build_object(
                    'cancelled',coalesce((SELECT sum(c.quantity)
                        FROM public.direct_cancellations c
                        WHERE c.store_id=shop AND c.order_id=o.id
                            AND c.line_id=(item->>'id')::uuid),0)) ORDER BY pos)
                    FROM jsonb_array_elements(o.details->'lines')
                        WITH ORDINALITY AS entry(item,pos)))
                FROM public.direct_orders o WHERE o.store_id=shop
                    AND (office OR o.actor=person)
                    AND (requested IS NULL OR o.id=requested)
                    AND (accepted IS NULL OR o.intent=accepted)
                    AND (boundary IS NULL OR (o.created_at,o.id)<(cutoff.created_at,cutoff.id))
                ORDER BY o.created_at DESC,o.id DESC LIMIT 13;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION order_page(uuid,uuid,boolean,uuid,uuid,uuid,boolean) FROM PUBLIC
    """)


def adjust() -> None:
    op.execute("""
        CREATE FUNCTION cancel_direct_units(shop uuid,person uuid,ord uuid,part uuid,
            units integer,command uuid) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE purchased integer; cancelled integer;
        BEGIN
            PERFORM public.require_order_access(shop,person,true);
            PERFORM FROM public.direct_orders WHERE store_id=shop AND id=ord FOR NO KEY UPDATE;
            SELECT (item->>'quantity')::integer INTO purchased FROM public.direct_orders o,
                jsonb_array_elements(o.details->'lines') item
                WHERE o.store_id=shop AND o.id=ord AND (item->>'id')::uuid=part;
            SELECT coalesce(sum(quantity),0) INTO cancelled FROM public.direct_cancellations
                WHERE store_id=shop AND order_id=ord AND line_id=part;
            IF purchased IS NULL OR units<1 OR cancelled+units>purchased THEN
                RAISE EXCEPTION 'Quantity unavailable' USING ERRCODE='23514';
            END IF;
            INSERT INTO public.direct_cancellations VALUES(shop,ord,part,units,command);
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION cancel_direct_units(uuid,uuid,uuid,uuid,integer,uuid) FROM PUBLIC
    """)
