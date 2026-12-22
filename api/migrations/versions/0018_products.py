"""Publish independent shirts and size ranges alongside the original ORLA-27."""

from alembic import op

revision = "0018_products"
down_revision = "0017_catalog"


def upgrade() -> None:
    # The original offer and its receipts included all four sizes. Constant defaults
    # preserve those records without bypassing forced tenant policies for a backfill.
    op.execute("""
        ALTER TABLE demo_offers
            ADD COLUMN sizes text[] NOT NULL DEFAULT ARRAY['P','M','G','GG'],
            ADD CONSTRAINT product_sku CHECK (
                length(sku) BETWEEN 3 AND 48 AND sku COLLATE "C" ~ '^[A-Z0-9]+(-[A-Z0-9]+)*$'
            ),
            ADD CONSTRAINT product_sizes CHECK (
                cardinality(sizes) BETWEEN 1 AND 4 AND sizes=array_remove(ARRAY[
                    CASE WHEN 'P'=ANY(sizes) THEN 'P' END,
                    CASE WHEN 'M'=ANY(sizes) THEN 'M' END,
                    CASE WHEN 'G'=ANY(sizes) THEN 'G' END,
                    CASE WHEN 'GG'=ANY(sizes) THEN 'GG' END
                ],NULL)
            )
    """)
    op.execute("""
        CREATE UNIQUE INDEX product_by_store ON demo_offers(store_id,sku COLLATE "C")
    """)
    op.execute("DROP INDEX one_demo_offer")
    op.execute("""
        ALTER TABLE catalog_changes
            DROP CONSTRAINT catalog_changes_store_id_fkey,
            DROP CONSTRAINT catalog_changes_store_id_revision_key,
            DROP CONSTRAINT catalog_changes_action_check,
            DROP CONSTRAINT catalog_changes_expected_revision_check,
            DROP CONSTRAINT catalog_changes_check1,
            ADD COLUMN sizes text[] NOT NULL DEFAULT ARRAY['P','M','G','GG'],
            ADD FOREIGN KEY(store_id,sku) REFERENCES demo_offers(store_id,sku),
            ADD UNIQUE(store_id,sku,revision),
            ADD CHECK(action IN ('create','save','publish','withdraw')),
            ADD CHECK(expected_revision>=0 AND (action='create')=(expected_revision=0)),
            ADD CHECK((action IN ('create','save'))=(requested_name IS NOT NULL))
    """)
    op.execute("""
        ALTER TABLE catalog_items DROP CONSTRAINT catalog_items_pkey,
            ADD PRIMARY KEY(store_id,offer_id)
    """)
    op.execute("""
        CREATE FUNCTION protect_product_identity() RETURNS trigger
        LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            IF (OLD.store_id,OLD.id,OLD.sku,OLD.sizes)
               IS DISTINCT FROM (NEW.store_id,NEW.id,NEW.sku,NEW.sizes) THEN
                RAISE EXCEPTION 'Product identity and sizes are immutable'
                    USING ERRCODE='23514',CONSTRAINT='product_identity';
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION protect_product_identity() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER protect_product_identity BEFORE UPDATE ON demo_offers
        FOR EACH ROW EXECUTE FUNCTION protect_product_identity()
    """)
    public_offers()
    purchase()
    private_catalog()
    change_product()
    legacy_catalog()


def public_offers() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION demo_offer(shop uuid) RETURNS SETOF demo_offers
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT o.* FROM public.demo_offers o JOIN public.store_hosts h USING(store_id)
            WHERE o.store_id=shop AND o.sku='ORLA-27' AND o.active AND h.active
              AND h.host ~ '^[a-z0-9-]+[.]localhost$'
            FOR SHARE OF h,o
        $$
    """)
    op.execute("""
        CREATE FUNCTION demo_product(shop uuid,product uuid) RETURNS SETOF demo_offers
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT o.* FROM public.demo_offers o JOIN public.store_hosts h USING(store_id)
            WHERE o.store_id=shop AND o.id=product AND o.active AND h.active
              AND h.host ~ '^[a-z0-9-]+[.]localhost$'
            FOR SHARE OF h,o
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION demo_product(uuid,uuid) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION demo_products(shop uuid,after_code text,quota integer)
        RETURNS SETOF demo_offers
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT o.* FROM public.demo_offers o JOIN public.store_hosts h USING(store_id)
            WHERE o.store_id=shop AND o.active AND h.active
              AND h.host ~ '^[a-z0-9-]+[.]localhost$'
              AND o.sku<>'ORLA-27' AND o.sku COLLATE "C">coalesce(after_code,'')
            ORDER BY o.sku COLLATE "C" LIMIT least(greatest(quota,0),13)
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION demo_products(uuid,text,integer) FROM PUBLIC")


def purchase() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION save_demo_purchase(
            shop uuid,person uuid,receipt uuid,intent uuid,
            product uuid,code text,version bigint,fit text,units integer,
            label text,price integer,placed timestamptz) RETURNS SETOF demo_purchases
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM public.require_demo_buyer(shop,person);
            RETURN QUERY INSERT INTO public.demo_purchases(
                store_id,id,actor,operation,offer_id,sku,revision,size,quantity,
                name,unit_cents,currency,placed_at
            )
            SELECT shop,receipt,person,intent,o.id,o.sku,o.revision,fit,units,
                   o.name,o.unit_cents,o.currency,placed
            FROM public.demo_product(shop,product) o
            WHERE o.sku=code AND o.revision=version AND fit=ANY(o.sizes)
              AND o.name=label AND o.unit_cents=price
            ON CONFLICT(store_id,actor,operation) DO NOTHING
            RETURNING *;
            IF FOUND THEN RETURN; END IF;

            RETURN QUERY SELECT p.* FROM public.demo_purchases p
            WHERE p.store_id=shop AND p.actor=person AND p.operation=intent;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Purchase does not match active offer' USING ERRCODE='23514';
            END IF;
        END $$
    """)


def private_catalog() -> None:
    op.execute("""
        CREATE FUNCTION catalog_products(shop uuid,person uuid,after_code text,quota integer)
        RETURNS TABLE(sku text,revision bigint,published_name text,published_cents integer,
                      draft_name text,draft_cents integer,sizes text[])
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM public.require_catalog_publisher(shop,person);
            RETURN QUERY
            SELECT o.sku,i.revision,CASE WHEN o.active THEN o.name END,
                CASE WHEN o.active THEN o.unit_cents END,i.draft_name,i.draft_cents,o.sizes
            FROM public.demo_offers o JOIN public.catalog_items i
                ON (i.store_id,i.offer_id)=(o.store_id,o.id)
            WHERE o.store_id=shop AND o.sku<>'ORLA-27'
              AND o.sku COLLATE "C">coalesce(after_code,'')
            ORDER BY o.sku COLLATE "C" LIMIT least(greatest(quota,0),13);
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION catalog_products(uuid,uuid,text,integer) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION lock_product(shop uuid,person uuid,code text)
        RETURNS TABLE(sku text,revision bigint,published_name text,published_cents integer,
                      draft_name text,draft_cents integer,sizes text[])
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM public.require_catalog_publisher(shop,person);
            -- As in 0017, publication and the revision trigger both lock offer before item.
            PERFORM FROM public.demo_offers o WHERE o.store_id=shop AND o.sku=code
            FOR NO KEY UPDATE OF o;
            IF NOT FOUND THEN
                -- Do not lock a newly committed draft without first locking its offer.
                RAISE EXCEPTION 'Unknown product'
                    USING ERRCODE='23514',CONSTRAINT='catalog_conflict';
            END IF;
            RETURN QUERY
            SELECT o.sku,i.revision,CASE WHEN o.active THEN o.name END,
                CASE WHEN o.active THEN o.unit_cents END,i.draft_name,i.draft_cents,o.sizes
            FROM public.catalog_items i JOIN public.demo_offers o
                ON (i.store_id,i.offer_id)=(o.store_id,o.id)
            WHERE i.store_id=shop AND o.sku=code FOR NO KEY UPDATE OF i;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Missing catalog item'
                    USING ERRCODE='23514',CONSTRAINT='catalog_conflict';
            END IF;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION lock_product(uuid,uuid,text) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION product_receipt(shop uuid,person uuid,intent uuid)
        RETURNS SETOF catalog_changes
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM public.require_catalog_publisher(shop,person);
            RETURN QUERY SELECT c.* FROM public.catalog_changes c
                WHERE c.store_id=shop AND c.actor=person AND c.operation=intent;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION product_receipt(uuid,uuid,uuid) FROM PUBLIC")


def change_product() -> None:
    op.execute("""
        CREATE FUNCTION change_product(shop uuid,person uuid,intent uuid,code text,
            choice text,expected bigint,label text,price integer,grade text[])
        RETURNS SETOF catalog_changes
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            product uuid;
            prior record;
            receipt public.catalog_changes%ROWTYPE;
        BEGIN
            PERFORM public.require_catalog_publisher(shop,person);
            IF choice='create' THEN
                IF expected IS DISTINCT FROM 0 OR code='ORLA-27' OR grade IS NULL THEN
                    RAISE EXCEPTION 'Invalid first draft'
                        USING ERRCODE='23514',CONSTRAINT='catalog_conflict';
                END IF;
                -- The unique key also serializes competing first drafts. The next
                -- statement can then see the receipt of a concurrent creator.
                INSERT INTO public.demo_offers(
                    store_id,id,sku,name,unit_cents,active,sizes
                ) VALUES(shop,gen_random_uuid(),code,label,price,false,grade)
                ON CONFLICT DO NOTHING RETURNING id INTO product;
            ELSE
                IF grade IS NOT NULL THEN
                    RAISE EXCEPTION 'Sizes cannot be changed'
                        USING ERRCODE='23514',CONSTRAINT='catalog_conflict';
                END IF;
                SELECT * INTO STRICT prior FROM public.lock_product(shop,person,code);
                SELECT o.id INTO STRICT product FROM public.demo_offers o
                    WHERE o.store_id=shop AND o.sku=code;
            END IF;

            SELECT c.* INTO receipt FROM public.catalog_changes c
                WHERE c.store_id=shop AND c.actor=person AND c.operation=intent;
            IF FOUND THEN
                IF (receipt.sku,receipt.action,receipt.expected_revision,
                    receipt.requested_name,receipt.requested_cents)
                    IS DISTINCT FROM (code,choice,expected,label,price)
                    OR (choice='create' AND receipt.sizes IS DISTINCT FROM grade) THEN
                    RAISE EXCEPTION 'Catalog operation already used'
                        USING ERRCODE='23514',CONSTRAINT='catalog_conflict';
                END IF;
                RETURN NEXT receipt;
                RETURN;
            END IF;

            IF choice='create' THEN
                IF product IS NULL THEN
                    RAISE EXCEPTION 'SKU already registered'
                        USING ERRCODE='23514',CONSTRAINT='catalog_conflict';
                END IF;
                INSERT INTO public.catalog_items(store_id,offer_id,draft_name,draft_cents)
                VALUES(shop,product,label,price);
            ELSIF prior.revision IS DISTINCT FROM expected
               OR (choice<>'save' AND (label IS NOT NULL OR price IS NOT NULL)) THEN
                RAISE EXCEPTION 'Stale or invalid catalog command'
                    USING ERRCODE='23514',CONSTRAINT='catalog_conflict';
            ELSIF choice='save' AND label IS NOT NULL AND price IS NOT NULL THEN
                UPDATE public.catalog_items SET draft_name=label,draft_cents=price,
                    revision=revision+1 WHERE store_id=shop AND offer_id=product;
            ELSIF choice='publish' AND prior.draft_name IS NOT NULL AND
                    (prior.draft_name,prior.draft_cents) IS DISTINCT FROM
                    (prior.published_name,prior.published_cents) THEN
                UPDATE public.demo_offers SET name=prior.draft_name,
                    unit_cents=prior.draft_cents,active=true
                WHERE store_id=shop AND id=product;
                UPDATE public.catalog_items SET draft_name=NULL,draft_cents=NULL
                    WHERE store_id=shop AND offer_id=product;
            ELSIF choice='withdraw' AND prior.published_name IS NOT NULL THEN
                UPDATE public.demo_offers SET active=false WHERE store_id=shop AND id=product;
                UPDATE public.catalog_items
                SET draft_name=coalesce(draft_name,prior.published_name),
                    draft_cents=coalesce(draft_cents,prior.published_cents)
                WHERE store_id=shop AND offer_id=product;
            ELSE
                RAISE EXCEPTION 'Invalid catalog transition'
                    USING ERRCODE='23514',CONSTRAINT='catalog_conflict';
            END IF;

            -- Two different SKUs can still race on the same operation key. Roll
            -- back the loser's entire transaction, including any provisional offer.
            RETURN QUERY INSERT INTO public.catalog_changes(
                store_id,actor,operation,action,expected_revision,requested_name,requested_cents,
                sku,revision,published_name,published_cents,draft_name,draft_cents,sizes
            )
            SELECT shop,person,intent,choice,expected,label,price,s.*
            FROM public.lock_product(shop,person,code) s
            ON CONFLICT (store_id,actor,operation) DO NOTHING RETURNING *;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Catalog operation already used'
                    USING ERRCODE='23514',CONSTRAINT='catalog_conflict';
            END IF;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION change_product(uuid,uuid,uuid,text,text,bigint,text,integer,text[])
        FROM PUBLIC
    """)


def legacy_catalog() -> None:
    # The previous release can coexist with the migration. A legacy caller can
    # neither mutate another shirt nor retrieve an additional product's receipt.
    op.execute("""
        CREATE OR REPLACE FUNCTION lock_catalog(shop uuid,person uuid)
        RETURNS TABLE(sku text,revision bigint,published_name text,published_cents integer,
                      draft_name text,draft_cents integer)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT p.sku,p.revision,p.published_name,p.published_cents,p.draft_name,p.draft_cents
            FROM public.lock_product(shop,person,'ORLA-27') p
        $$
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION catalog_receipt(shop uuid,person uuid,intent uuid)
        RETURNS SETOF catalog_changes
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT c.* FROM public.product_receipt(shop,person,intent) c WHERE c.sku='ORLA-27'
        $$
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION change_catalog(shop uuid,person uuid,intent uuid,choice text,
            expected bigint,label text,price integer) RETURNS SETOF catalog_changes
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT * FROM public.change_product(
                shop,person,intent,'ORLA-27',choice,expected,label,price,NULL
            )
        $$
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve as grades e as publicações. Use uma migração corretiva.")
