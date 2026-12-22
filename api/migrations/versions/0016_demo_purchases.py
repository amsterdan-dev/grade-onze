"""Isolate the single-line purchase rehearsal from payments and inventory."""

from alembic import op

revision = "0016_demo_purchases"
down_revision = "0015_moderation"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE demo_offers(
            store_id uuid REFERENCES stores,
            id uuid,
            sku text NOT NULL CHECK(length(btrim(sku))>0),
            name text NOT NULL CHECK(length(btrim(name))>0),
            revision bigint NOT NULL DEFAULT 1 CHECK(revision>0),
            unit_cents integer NOT NULL CHECK(unit_cents>0),
            currency text NOT NULL DEFAULT 'BRL' CHECK(currency='BRL'),
            active boolean NOT NULL DEFAULT true,
            PRIMARY KEY(store_id,id)
        )
    """)
    op.execute("CREATE UNIQUE INDEX one_demo_offer ON demo_offers(store_id) WHERE active")
    op.execute("""
        CREATE TABLE demo_buyers(
            store_id uuid,
            actor uuid,
            active boolean NOT NULL DEFAULT true,
            PRIMARY KEY(store_id,actor),
            FOREIGN KEY(store_id,actor) REFERENCES members(store_id,actor)
        )
    """)
    op.execute("""
        CREATE TABLE demo_purchases(
            store_id uuid,
            id uuid,
            actor uuid NOT NULL,
            operation uuid NOT NULL,
            offer_id uuid NOT NULL,
            sku text NOT NULL,
            revision bigint NOT NULL CHECK(revision>0),
            size text NOT NULL CHECK(size IN ('P','M','G','GG')),
            quantity integer NOT NULL CHECK(quantity BETWEEN 1 AND 10),
            name text NOT NULL,
            unit_cents integer NOT NULL CHECK(unit_cents>0),
            currency text NOT NULL CHECK(currency='BRL'),
            placed_at timestamptz NOT NULL,
            PRIMARY KEY(store_id,id),
            UNIQUE(store_id,actor,operation),
            FOREIGN KEY(store_id,actor) REFERENCES demo_buyers(store_id,actor),
            FOREIGN KEY(store_id,offer_id) REFERENCES demo_offers(store_id,id)
        )
    """)
    op.execute("""
        CREATE INDEX demo_purchase_history
        ON demo_purchases(store_id,actor,placed_at DESC,id DESC)
    """)
    for table in ("demo_offers", "demo_buyers", "demo_purchases"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY tenant ON {table} TO grade_schema
            USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
            WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        """)
    op.execute("""
        CREATE POLICY personal ON demo_purchases AS RESTRICTIVE TO grade_schema
        USING (actor=nullif(current_setting('app.buyer_id',true),'')::uuid)
        WITH CHECK (actor=nullif(current_setting('app.buyer_id',true),'')::uuid)
    """)
    offer()
    buyer()
    receipts()


def offer() -> None:
    op.execute("""
        CREATE FUNCTION revise_demo_offer() RETURNS trigger
        LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            IF (NEW.sku,NEW.name,NEW.unit_cents,NEW.active)
                IS DISTINCT FROM (OLD.sku,OLD.name,OLD.unit_cents,OLD.active) THEN
                NEW.revision:=greatest(NEW.revision,OLD.revision+1);
            ELSIF NEW.revision<OLD.revision THEN
                RAISE EXCEPTION 'Stale offer revision' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION revise_demo_offer() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER revise_demo_offer BEFORE UPDATE ON demo_offers
        FOR EACH ROW EXECUTE FUNCTION revise_demo_offer()
    """)
    op.execute("""
        CREATE FUNCTION demo_offer(shop uuid) RETURNS SETOF demo_offers
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT o.* FROM public.demo_offers o
            JOIN public.store_hosts h USING(store_id)
            WHERE o.store_id=shop AND o.active AND h.active
              AND h.host ~ '^[a-z0-9-]+[.]localhost$'
            FOR SHARE OF h,o
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION demo_offer(uuid) FROM PUBLIC")


def buyer() -> None:
    op.execute("""
        CREATE FUNCTION rotate_buyer_sessions() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            IF TG_OP='UPDATE' THEN
                IF (NEW.store_id,NEW.actor) IS DISTINCT FROM (OLD.store_id,OLD.actor) THEN
                    RAISE EXCEPTION 'Buyer binding is immutable' USING ERRCODE='23514';
                END IF;
                IF NEW.active=OLD.active THEN RETURN NULL; END IF;
            END IF;
            IF TG_OP='DELETE' THEN
                DELETE FROM public.sessions WHERE store_id=OLD.store_id AND actor=OLD.actor;
            ELSE
                DELETE FROM public.sessions WHERE store_id=NEW.store_id AND actor=NEW.actor;
            END IF;
            RETURN NULL;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION rotate_buyer_sessions() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER rotate_buyer_sessions AFTER INSERT OR UPDATE OR DELETE ON demo_buyers
        FOR EACH ROW EXECUTE FUNCTION rotate_buyer_sessions()
    """)
    op.execute("""
        CREATE FUNCTION authorize_demo_buyer(shop uuid,person uuid) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM set_config('app.buyer_id','',true);
            -- The session is locked first. Buyer and membership changes revoke it
            -- in their transaction. Do not acquire their row locks in reverse order.
            PERFORM FROM public.demo_buyers b
            JOIN public.members m USING(store_id,actor)
            JOIN public.sessions s USING(store_id,actor)
            JOIN public.store_hosts h USING(store_id)
            WHERE b.store_id=shop AND b.actor=person AND b.active AND m.active AND h.active
              AND h.host ~ '^[a-z0-9-]+[.]localhost$' AND right(m.email,5)='.test'
              AND s.token=current_setting('app.purchase_session',true)
              AND s.started>clock_timestamp()-interval '8 hours'
              AND s.last_seen>clock_timestamp()-interval '30 minutes'
            FOR SHARE OF h,s;
            IF NOT FOUND THEN RETURN false; END IF;
            PERFORM set_config('app.buyer_id',person::text,true);
            RETURN true;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION authorize_demo_buyer(uuid,uuid) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION require_demo_buyer(shop uuid,person uuid) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            IF nullif(current_setting('app.buyer_id',true),'')::uuid IS DISTINCT FROM person
                OR NOT public.authorize_demo_buyer(shop,person) THEN
                RAISE EXCEPTION 'Buyer authorization required'
                    USING ERRCODE='42501',CONSTRAINT='demo_buyer_access';
            END IF;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION require_demo_buyer(uuid,uuid) FROM PUBLIC")


def receipts() -> None:
    op.execute("""
        CREATE FUNCTION demo_receipts(shop uuid,person uuid,intent uuid)
        RETURNS SETOF demo_purchases
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM public.require_demo_buyer(shop,person);
            RETURN QUERY SELECT p.* FROM public.demo_purchases p
            WHERE p.store_id=shop AND p.actor=person AND (intent IS NULL OR p.operation=intent)
            ORDER BY p.placed_at DESC,p.id DESC LIMIT 10;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION demo_receipts(uuid,uuid,uuid) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION save_demo_purchase(shop uuid,person uuid,receipt uuid,intent uuid,
            product uuid,code text,version bigint,fit text,units integer,
            label text,price integer,placed timestamptz) RETURNS SETOF demo_purchases
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM public.require_demo_buyer(shop,person);
            -- Copy the locked offer, never a client-supplied price or title.
            RETURN QUERY INSERT INTO public.demo_purchases(
                store_id,id,actor,operation,offer_id,sku,revision,size,quantity,
                name,unit_cents,currency,placed_at
            )
            SELECT shop,receipt,person,intent,o.id,o.sku,o.revision,fit,units,
                   o.name,o.unit_cents,o.currency,placed
            FROM public.demo_offer(shop) o
            WHERE o.id=product AND o.sku=code AND o.revision=version
              AND o.name=label AND o.unit_cents=price
            ON CONFLICT(store_id,actor,operation) DO NOTHING
            RETURNING *;
            IF FOUND THEN RETURN; END IF;

            -- A competing commit becomes visible in this next READ COMMITTED statement.
            RETURN QUERY SELECT p.* FROM public.demo_purchases p
            WHERE p.store_id=shop AND p.actor=person AND p.operation=intent;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Purchase does not match active offer' USING ERRCODE='23514';
            END IF;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION save_demo_purchase(
            uuid,uuid,uuid,uuid,uuid,text,bigint,text,integer,text,integer,timestamptz
        ) FROM PUBLIC
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve os pedidos e as condições aceitas na compra de teste.")
