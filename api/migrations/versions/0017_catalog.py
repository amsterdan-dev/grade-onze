"""Publish the existing shirt without exposing the merchant's working draft."""

from alembic import op

revision = "0017_catalog"
down_revision = "0016_demo_purchases"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE catalog_publishers(
            store_id uuid,
            actor uuid,
            active boolean NOT NULL DEFAULT true,
            PRIMARY KEY(store_id,actor),
            FOREIGN KEY(store_id,actor) REFERENCES members(store_id,actor)
        )
    """)
    op.execute("""
        CREATE TABLE catalog_items(
            store_id uuid PRIMARY KEY,
            offer_id uuid NOT NULL,
            revision bigint NOT NULL DEFAULT 1 CHECK(revision BETWEEN 1 AND 9007199254740991),
            draft_name text CHECK(length(btrim(draft_name)) BETWEEN 3 AND 80),
            draft_cents integer CHECK(draft_cents BETWEEN 1 AND 9999999),
            CHECK((draft_name IS NULL)=(draft_cents IS NULL)),
            FOREIGN KEY(store_id,offer_id) REFERENCES demo_offers(store_id,id)
        )
    """)
    op.execute("""
        CREATE TABLE catalog_changes(
            store_id uuid REFERENCES catalog_items,
            -- Historical identifier checked through the publisher binding. A live
            -- member FK here would lock the account *after* locking its session.
            actor uuid,
            operation uuid,
            action text NOT NULL CHECK(action IN ('save','publish','withdraw')),
            expected_revision bigint NOT NULL CHECK(expected_revision>0),
            requested_name text,
            requested_cents integer,
            sku text NOT NULL,
            revision bigint NOT NULL CHECK(revision=expected_revision+1),
            published_name text,
            published_cents integer,
            draft_name text,
            draft_cents integer,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY(store_id,actor,operation),
            UNIQUE(store_id,revision),
            CHECK((action='save')=(requested_name IS NOT NULL)),
            CHECK((requested_name IS NULL)=(requested_cents IS NULL)),
            CHECK((published_name IS NULL)=(published_cents IS NULL)),
            CHECK((draft_name IS NULL)=(draft_cents IS NULL))
        )
    """)
    for table in ("catalog_publishers", "catalog_items", "catalog_changes"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY tenant ON {table} TO grade_schema
            USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
            WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        """)
    publisher_access()
    lock_and_read()
    record_change()


def publisher_access() -> None:
    op.execute("""
        CREATE FUNCTION rotate_publisher_sessions() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            IF TG_OP='UPDATE' THEN
                IF (NEW.store_id,NEW.actor) IS DISTINCT FROM (OLD.store_id,OLD.actor) THEN
                    RAISE EXCEPTION 'Publisher binding is immutable' USING ERRCODE='23514';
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
    op.execute("REVOKE ALL ON FUNCTION rotate_publisher_sessions() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER rotate_publisher_sessions AFTER INSERT OR UPDATE OR DELETE
        ON catalog_publishers FOR EACH ROW EXECUTE FUNCTION rotate_publisher_sessions()
    """)
    op.execute("""
        CREATE FUNCTION require_catalog_publisher(shop uuid, person uuid) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            -- StoreAccess already locked host and session, in that order. Both the
            -- member and publisher triggers revoke sessions. Do not lock them in reverse.
            PERFORM FROM public.catalog_publishers p
            JOIN public.members m USING(store_id,actor)
            JOIN public.sessions s USING(store_id,actor)
            JOIN public.store_hosts h USING(store_id)
            WHERE p.store_id=shop AND p.actor=person AND p.active AND m.active AND m.can_edit
              AND h.active AND h.host IN ('aurora.localhost','mare.localhost')
              AND right(m.email,5)='.test'
              AND s.token=current_setting('app.purchase_session',true)
              AND s.started>clock_timestamp()-interval '8 hours'
              AND s.last_seen>clock_timestamp()-interval '30 minutes'
            FOR SHARE OF h,s;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Publisher authorization required'
                    USING ERRCODE='42501',CONSTRAINT='catalog_access';
            END IF;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION require_catalog_publisher(uuid,uuid) FROM PUBLIC")


def lock_and_read() -> None:
    # Any change to the offer, even via a maintenance session, invalidates a panel preview.
    op.execute("""
        CREATE FUNCTION revise_catalog() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            UPDATE public.catalog_items SET revision=revision+1
            WHERE store_id=NEW.store_id AND offer_id=NEW.id;
            RETURN NULL;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION revise_catalog() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER revise_catalog AFTER UPDATE ON demo_offers
        FOR EACH ROW WHEN (OLD.revision<>NEW.revision) EXECUTE FUNCTION revise_catalog()
    """)
    op.execute("""
        CREATE FUNCTION lock_catalog(shop uuid,person uuid)
        RETURNS TABLE(sku text,revision bigint,published_name text,published_cents integer,
                      draft_name text,draft_cents integer)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM public.require_catalog_publisher(shop,person);
            -- Acquire the offer first, matching the update trigger. Read the draft in
            -- a fresh READ COMMITTED statement after a competing publisher has committed.
            PERFORM FROM public.demo_offers o JOIN public.catalog_items i
                ON (i.store_id,i.offer_id)=(o.store_id,o.id)
            WHERE o.store_id=shop FOR NO KEY UPDATE OF o;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'No catalog for publisher'
                    USING ERRCODE='42501',CONSTRAINT='catalog_access';
            END IF;
            RETURN QUERY
            SELECT o.sku,i.revision,CASE WHEN o.active THEN o.name END,
                CASE WHEN o.active THEN o.unit_cents END,i.draft_name,i.draft_cents
            FROM public.catalog_items i JOIN public.demo_offers o
                ON (i.store_id,i.offer_id)=(o.store_id,o.id)
            WHERE i.store_id=shop FOR NO KEY UPDATE OF i;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION lock_catalog(uuid,uuid) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION catalog_receipt(shop uuid,person uuid,intent uuid)
        RETURNS SETOF catalog_changes
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM public.require_catalog_publisher(shop,person);
            RETURN QUERY SELECT c.* FROM public.catalog_changes c
                WHERE c.store_id=shop AND c.actor=person AND c.operation=intent;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION catalog_receipt(uuid,uuid,uuid) FROM PUBLIC")


def record_change() -> None:
    op.execute("""
        CREATE FUNCTION change_catalog(shop uuid,person uuid,intent uuid,choice text,
            expected bigint,label text,price integer) RETURNS SETOF catalog_changes
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            prior record;
            receipt public.catalog_changes%ROWTYPE;
        BEGIN
            SELECT * INTO STRICT prior FROM public.lock_catalog(shop,person);
            SELECT c.* INTO receipt FROM public.catalog_changes c
                WHERE c.store_id=shop AND c.actor=person AND c.operation=intent;
            IF FOUND THEN
                IF (receipt.action,receipt.expected_revision,
                    receipt.requested_name,receipt.requested_cents)
                    IS DISTINCT FROM (choice,expected,label,price) THEN
                    RAISE EXCEPTION 'Catalog operation already used'
                        USING ERRCODE='23514',CONSTRAINT='catalog_conflict';
                END IF;
                RETURN NEXT receipt;
                RETURN;
            END IF;

            IF prior.revision IS DISTINCT FROM expected
               OR (choice<>'save' AND (label IS NOT NULL OR price IS NOT NULL)) THEN
                RAISE EXCEPTION 'Stale or invalid catalog command'
                    USING ERRCODE='23514',CONSTRAINT='catalog_conflict';
            END IF;
            IF choice='save' AND label IS NOT NULL AND price IS NOT NULL THEN
                UPDATE public.catalog_items SET draft_name=label,draft_cents=price,
                    revision=revision+1 WHERE store_id=shop;
            ELSIF choice='publish' AND prior.draft_name IS NOT NULL AND
                    (prior.draft_name,prior.draft_cents) IS DISTINCT FROM
                    (prior.published_name,prior.published_cents) THEN
                UPDATE public.demo_offers o SET name=prior.draft_name,
                    unit_cents=prior.draft_cents,active=true
                FROM public.catalog_items i
                WHERE i.store_id=shop AND (i.store_id,i.offer_id)=(o.store_id,o.id);
                UPDATE public.catalog_items SET draft_name=NULL,draft_cents=NULL
                    WHERE store_id=shop;
            ELSIF choice='withdraw' AND prior.published_name IS NOT NULL THEN
                UPDATE public.demo_offers o SET active=false FROM public.catalog_items i
                WHERE i.store_id=shop AND (i.store_id,i.offer_id)=(o.store_id,o.id);
                UPDATE public.catalog_items
                SET draft_name=coalesce(draft_name,prior.published_name),
                    draft_cents=coalesce(draft_cents,prior.published_cents)
                WHERE store_id=shop;
            ELSE
                RAISE EXCEPTION 'Invalid catalog transition'
                    USING ERRCODE='23514',CONSTRAINT='catalog_conflict';
            END IF;

            RETURN QUERY INSERT INTO public.catalog_changes(
                store_id,actor,operation,action,expected_revision,requested_name,requested_cents,
                sku,revision,published_name,published_cents,draft_name,draft_cents
            )
            SELECT shop,person,intent,choice,expected,label,price,s.*
            FROM public.lock_catalog(shop,person) s RETURNING *;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION change_catalog(uuid,uuid,uuid,text,bigint,text,integer)
        FROM PUBLIC
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve as publicações e os rascunhos. Use uma migração corretiva.")
