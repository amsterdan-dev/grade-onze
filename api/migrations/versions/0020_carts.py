"""Give each buyer one versioned basket per shop, independent of HTTP operation keys."""

from alembic import op

revision = "0020_carts"
down_revision = "0019_listings"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE carts(
            store_id uuid,
            actor uuid,
            intent uuid NOT NULL,
            revision bigint NOT NULL DEFAULT 1 CHECK(revision BETWEEN 1 AND 9007199254740991),
            lines jsonb NOT NULL DEFAULT '[]'::jsonb
                CHECK(jsonb_typeof(lines)='array' AND jsonb_array_length(lines)<=20),
            delivery text NOT NULL DEFAULT 'pickup' CHECK(delivery IN ('pickup','shipping')),
            coupon text CHECK(coupon='TORCIDA10'),
            valid_until timestamptz,
            CHECK((coupon IS NULL)=(valid_until IS NULL)),
            PRIMARY KEY(store_id,actor),
            UNIQUE(store_id,intent),
            FOREIGN KEY(store_id,actor) REFERENCES demo_buyers(store_id,actor)
        )
    """)
    op.execute("""
        CREATE TABLE cart_changes(
            store_id uuid,
            actor uuid,
            operation uuid,
            request jsonb NOT NULL,
            result jsonb NOT NULL,
            PRIMARY KEY(store_id,actor,operation),
            FOREIGN KEY(store_id,actor) REFERENCES carts(store_id,actor)
        )
    """)
    for table in ("carts", "cart_changes"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY personal ON {table} TO grade_schema USING (
                store_id=nullif(current_setting('app.store_id',true),'')::uuid
                AND actor=nullif(current_setting('app.buyer_id',true),'')::uuid
            )
        """)
    shop()
    basket()
    receipts()


def shop() -> None:
    # The inventory migration replaces this read model. Only definer functions may use it.
    op.execute("""
        CREATE FUNCTION stock_free(shop uuid,variant text,sizing text) RETURNS integer
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT 30
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION stock_free(uuid,text,text) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION cart_shop(
            shop uuid,needle text,hue text,fit text,after_code text
        ) RETURNS TABLE (
            id uuid,sku text,name text,revision bigint,unit_cents integer,sizes text[],
            blue text[],white text[],green text[]
        ) LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            WITH available AS (
                SELECT o.id,o.sku,o.name,o.revision,o.unit_cents,o.sizes,
                    ARRAY(SELECT s FROM unnest(o.sizes) s
                          WHERE public.stock_free(shop,o.sku||'-AZ',s)>0) AS blue,
                    ARRAY(SELECT s FROM unnest(o.sizes) s
                          WHERE public.stock_free(shop,o.sku||'-BR',s)>0) AS white,
                    ARRAY(SELECT s FROM unnest(o.sizes) s
                          WHERE o.sku='ORLA-27' AND public.stock_free(shop,o.sku||'-VD',s)>0
                    ) AS green
                FROM public.demo_offers o JOIN public.store_hosts h USING(store_id)
                WHERE o.store_id=shop AND o.active AND h.active
                  AND h.host ~ '^[a-z0-9-]+[.]localhost$'
                  AND o.sku COLLATE "C">coalesce(after_code,'')
                  AND (needle IS NULL OR strpos(lower(o.name),lower(needle))>0
                       OR strpos(lower(o.sku),lower(needle))>0)
            )
            SELECT a.* FROM available a
            WHERE (hue IS NULL AND fit IS NULL)
                OR ((hue IS NULL OR hue='blue') AND cardinality(a.blue)>0
                    AND (fit IS NULL OR fit=ANY(a.blue)))
                OR ((hue IS NULL OR hue='white') AND cardinality(a.white)>0
                    AND (fit IS NULL OR fit=ANY(a.white)))
                OR ((hue IS NULL OR hue='green') AND cardinality(a.green)>0
                    AND (fit IS NULL OR fit=ANY(a.green)))
            ORDER BY a.sku COLLATE "C" LIMIT 13
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION cart_shop(uuid,text,text,text,text) FROM PUBLIC")


def basket() -> None:
    op.execute("""
        CREATE FUNCTION cart_lock(shop uuid,person uuid,initial uuid) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            current_cart jsonb;
        BEGIN
            PERFORM public.require_demo_buyer(shop,person);
            INSERT INTO public.carts(store_id,actor,intent) VALUES(shop,person,initial)
            ON CONFLICT(store_id,actor) DO NOTHING;
            SELECT to_jsonb(c) INTO STRICT current_cart FROM public.carts c
            WHERE store_id=shop AND actor=person FOR NO KEY UPDATE;
            RETURN current_cart;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION cart_lock(uuid,uuid,uuid) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION cart_write(
            shop uuid,person uuid,prior uuid,expected bigint,document jsonb
        ) RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            original public.carts%ROWTYPE;
            proposed jsonb:=document->'lines';
        BEGIN
            PERFORM public.require_demo_buyer(shop,person);
            SELECT * INTO original FROM public.carts
            WHERE store_id=shop AND actor=person AND intent=prior AND revision=expected
            FOR NO KEY UPDATE;
            IF NOT FOUND OR (document->>'intent')::uuid=prior
                OR (document->>'revision')::bigint<>expected+1 THEN
                RETURN 'stale';
            END IF;

            -- Existing lines survive a catalog change. Only check stock for new choices.
            -- An unavailable line must still be removable from a multi-line basket.
            IF EXISTS (
                SELECT 1 FROM jsonb_array_elements(proposed) p
                WHERE NOT EXISTS (
                    SELECT 1 FROM jsonb_array_elements(original.lines) previous WHERE previous=p
                ) AND public.stock_free(shop,p->>'sku',p->>'size') < (
                    SELECT sum((item->>'quantity')::integer)
                    FROM jsonb_array_elements(proposed) item
                    WHERE item->>'sku'=p->>'sku' AND item->>'size'=p->>'size'
                )
            ) THEN
                RETURN 'unavailable';
            END IF;

            UPDATE public.carts SET intent=(document->>'intent')::uuid,revision=expected+1,
                lines=proposed,delivery=document->>'delivery',coupon=document->>'coupon',
                valid_until=(document->>'valid_until')::timestamptz
            WHERE store_id=shop AND actor=person;
            RETURN 'saved';
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION cart_write(uuid,uuid,uuid,bigint,jsonb) FROM PUBLIC")


def receipts() -> None:
    op.execute("""
        CREATE FUNCTION cart_replay(shop uuid,person uuid,attempt uuid) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM public.require_demo_buyer(shop,person);
            RETURN (SELECT jsonb_build_object('request',request,'result',result)
                    FROM public.cart_changes
                    WHERE store_id=shop AND actor=person AND operation=attempt);
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION cart_replay(uuid,uuid,uuid) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION cart_record(
            shop uuid,person uuid,attempt uuid,command jsonb,outcome jsonb
        ) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM public.require_demo_buyer(shop,person);
            INSERT INTO public.cart_changes(store_id,actor,operation,request,result)
            VALUES(shop,person,attempt,command,outcome);
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION cart_record(uuid,uuid,uuid,jsonb,jsonb) FROM PUBLIC")
