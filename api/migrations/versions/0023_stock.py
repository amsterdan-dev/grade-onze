"""Allocate a shop's stock per order line, never per provider notification."""

from alembic import op

revision = "0023_stock"
down_revision = "0022_checkout"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE stock_allocations(
            store_id uuid,
            order_id uuid,
            line_id uuid,
            sku text NOT NULL CHECK(length(sku) BETWEEN 3 AND 51),
            size text NOT NULL CHECK(size IN ('P','M','G','GG')),
            quantity integer NOT NULL CHECK(quantity BETWEEN 1 AND 10),
            cancelled integer NOT NULL DEFAULT 0 CHECK(cancelled BETWEEN 0 AND quantity),
            state text NOT NULL DEFAULT 'reserved'
                CHECK(state IN ('reserved','committed','released')),
            PRIMARY KEY(store_id,order_id,line_id),
            FOREIGN KEY(store_id,order_id) REFERENCES direct_orders(store_id,id)
        )
    """)
    op.execute("""
        CREATE INDEX stock_by_fit ON stock_allocations(store_id,sku,size,order_id)
        WHERE state<>'released' AND cancelled<quantity
    """)
    op.execute("ALTER TABLE stock_allocations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE stock_allocations FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY in_store ON stock_allocations TO grade_schema
        USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
    """)
    availability()
    reservation()
    settlement()
    cancellation()


def availability() -> None:
    # The local collection starts with thirty units of each variant and size.
    # Expiration must not depend on the worker running or the bank answering.
    op.execute("""
        CREATE OR REPLACE FUNCTION stock_free(shop uuid,variant text,sizing text)
        RETURNS integer LANGUAGE sql STABLE
        SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT 30-coalesce(sum(a.quantity-a.cancelled),0)::integer
            FROM public.stock_allocations a
            JOIN public.direct_orders o ON o.store_id=a.store_id AND o.id=a.order_id
            WHERE a.store_id=shop AND a.sku=variant AND a.size=sizing
                AND a.state<>'released' AND a.cancelled<a.quantity
                AND (a.state='committed' OR o.expires_at>statement_timestamp())
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION stock_free(uuid,text,text) FROM PUBLIC")
    op.execute("""
        CREATE OR REPLACE FUNCTION stock_state(shop uuid,ord uuid) RETURNS text
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT CASE
                WHEN bool_or(a.state='committed') THEN 'committed'
                WHEN bool_or(a.state='reserved' AND o.expires_at>statement_timestamp())
                    THEN 'reserved'
                ELSE 'released' END
            FROM public.stock_allocations a
            JOIN public.direct_orders o ON o.store_id=a.store_id AND o.id=a.order_id
            WHERE a.store_id=shop AND a.order_id=ord AND a.cancelled<a.quantity
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION stock_state(uuid,uuid) FROM PUBLIC")


def reservation() -> None:
    # Empty balances have no row yet. Both a new reservation and a capture near
    # expiration need the same lock before comparing time and remaining units.
    op.execute("""
        CREATE FUNCTION stock_lock(shop uuid,lines jsonb) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE bucket bigint;
        BEGIN
            FOR bucket IN
                SELECT DISTINCT hashtextextended(
                    'stock/'||shop::text||'/'||(item->>'sku')||'/'||(item->>'size'),0
                ) FROM jsonb_array_elements(lines) item ORDER BY 1
            LOOP
                PERFORM pg_advisory_xact_lock(bucket);
            END LOOP;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION stock_lock(uuid,jsonb) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION stock_reserve(shop uuid,person uuid,ord uuid) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            lines jsonb;
            deadline timestamptz;
        BEGIN
            IF shop IS DISTINCT FROM nullif(current_setting('app.store_id',true),'')::uuid
                OR NOT public.authorize_demo_buyer(shop,person) THEN RETURN false; END IF;
            SELECT o.details->'lines',o.expires_at INTO lines,deadline
            FROM public.direct_orders o
            WHERE o.store_id=shop AND o.id=ord AND o.actor=person FOR NO KEY UPDATE;
            IF NOT FOUND OR lines IS NULL THEN RETURN false; END IF;
            PERFORM public.stock_lock(shop,lines);
            IF EXISTS (SELECT FROM public.stock_allocations
                       WHERE store_id=shop AND order_id=ord) THEN
                RETURN public.stock_state(shop,ord)<>'released';
            END IF;

            -- Two different prints can draw units from the same physical bin.
            IF deadline<=clock_timestamp() OR EXISTS (
                SELECT 1 FROM jsonb_array_elements(lines) item
                GROUP BY item->>'sku',item->>'size'
                HAVING sum((item->>'quantity')::integer)>
                    public.stock_free(shop,item->>'sku',item->>'size')
            ) THEN RETURN false; END IF;
            INSERT INTO public.stock_allocations(store_id,order_id,line_id,sku,size,quantity)
            SELECT shop,ord,(item->>'id')::uuid,item->>'sku',item->>'size',
                (item->>'quantity')::integer FROM jsonb_array_elements(lines) item;
            RETURN FOUND;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION stock_reserve(uuid,uuid,uuid) FROM PUBLIC")


def settlement() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION payment_fulfillable(shop uuid,ord uuid) RETURNS boolean
        LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            lines jsonb;
            decision text:='released';
        BEGIN
            SELECT o.details->'lines' INTO lines
            FROM public.direct_orders o WHERE o.store_id=shop AND o.id=ord;
            -- A payment may originate in another context without a retail order.
            IF NOT FOUND THEN RETURN true; END IF;
            PERFORM public.stock_lock(shop,lines);

            -- Never reuse a deadline check made before the lock wait. Record the
            -- decision now, in the very transaction that records the capture.
            IF EXISTS (
                SELECT FROM public.direct_orders o
                JOIN public.payment_orders p ON p.store_id=o.store_id AND p.order_id=o.id
                JOIN public.store_hosts h ON h.store_id=o.store_id
                WHERE o.store_id=shop AND o.id=ord AND o.expires_at>clock_timestamp()
                    AND p.suspension IS NULL AND h.active
            ) THEN decision:='committed'; END IF;
            UPDATE public.stock_allocations SET state=decision
            WHERE store_id=shop AND order_id=ord AND state='reserved';
            RETURN public.stock_state(shop,ord)='committed';
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION payment_fulfillable(uuid,uuid) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION stock_settle() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            IF NEW.state='paid' AND OLD.state<>'expired' THEN
                -- The ordinary charge path already decided the allocation. This
                -- protects an independent payment transition, including a hold.
                IF EXISTS (SELECT FROM public.stock_allocations
                           WHERE store_id=NEW.store_id AND order_id=NEW.order_id
                               AND state='reserved') THEN
                    PERFORM public.payment_fulfillable(NEW.store_id,NEW.order_id);
                END IF;
            ELSE
                UPDATE public.stock_allocations SET state='released'
                WHERE store_id=NEW.store_id AND order_id=NEW.order_id AND state='reserved';
            END IF;
            RETURN NULL;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION stock_settle() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER stock_settle AFTER UPDATE OF state ON payment_attempts
        FOR EACH ROW WHEN (NEW.adjustment_id IS NULL AND OLD.state IS DISTINCT FROM NEW.state
                           AND NEW.state IN ('expired','paid'))
        EXECUTE FUNCTION stock_settle()
    """)


def cancellation() -> None:
    op.execute("""
        CREATE FUNCTION stock_cancel() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            UPDATE public.stock_allocations SET cancelled=cancelled+NEW.quantity
            WHERE store_id=NEW.store_id AND order_id=NEW.order_id AND line_id=NEW.line_id
                AND state='committed' AND quantity-cancelled>=NEW.quantity;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'No committed units for this line'
                    USING ERRCODE='23514',CONSTRAINT='stock_conflict';
            END IF;
            RETURN NULL;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION stock_cancel() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER stock_cancel AFTER INSERT ON direct_cancellations
        FOR EACH ROW EXECUTE FUNCTION stock_cancel()
    """)
