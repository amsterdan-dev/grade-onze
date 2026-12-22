"""Moderate published shirts with separate scope and a single-use passkey decision."""

from alembic import op

revision = "0019_listings"
down_revision = "0018_products"


def upgrade() -> None:
    op.execute("ALTER TABLE moderators ADD COLUMN listings_seeded boolean NOT NULL DEFAULT false")
    op.execute("""
        ALTER TABLE moderation_sessions
        ADD COLUMN visible_listings jsonb NOT NULL DEFAULT '[]'::jsonb
    """)
    op.execute("""
        CREATE TABLE listing_scope(
            actor uuid REFERENCES moderators,
            store_id uuid REFERENCES store_hosts,
            PRIMARY KEY(actor,store_id)
        )
    """)
    op.execute("""
        CREATE TABLE listing_trials(
            token text PRIMARY KEY REFERENCES moderation_sessions ON DELETE CASCADE,
            trial_id uuid NOT NULL UNIQUE,
            challenge bytea CHECK(octet_length(challenge) BETWEEN 32 AND 128),
            intent jsonb NOT NULL,
            epoch bigint,
            expires_at timestamptz NOT NULL,
            taken_by xid8,
            CHECK((challenge IS NULL)=(taken_by IS NOT NULL)),
            CHECK((intent->'decision'='null'::jsonb)=(epoch IS NULL))
        )
    """)
    for table in ("listing_scope", "listing_trials"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY central ON {table} TO grade_schema USING (true) WITH CHECK (true)
        """)
    op.execute("""
        CREATE FUNCTION rotate_listing_scope() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            -- rotate_moderation also deletes sessions and their outstanding trials.
            UPDATE public.moderators SET generation=generation+1
            WHERE actor IN (OLD.actor,NEW.actor);
            RETURN NULL;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION rotate_listing_scope() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER rotate_listing_scope AFTER INSERT OR UPDATE OR DELETE ON listing_scope
        FOR EACH ROW EXECUTE FUNCTION rotate_listing_scope()
    """)
    publication()
    receipts()
    queue()
    target()
    trials()
    finish()


def receipts() -> None:
    op.execute("""
        CREATE TABLE listing_receipts(
            id uuid PRIMARY KEY,
            actor uuid NOT NULL REFERENCES moderators,
            store_id uuid NOT NULL,
            offer_id uuid NOT NULL,
            revision bigint NOT NULL CHECK(revision>0),
            action text NOT NULL,
            reason text NOT NULL,
            target jsonb NOT NULL,
            epoch bigint NOT NULL,
            recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            FOREIGN KEY(store_id,offer_id) REFERENCES demo_offers(store_id,id),
            UNIQUE(store_id,offer_id,revision),
            CHECK((action='hold' AND reason IN ('identity','description'))
               OR (action='release' AND reason='resolved'))
        )
    """)
    # No UPDATE or DELETE policy, even for the owner running a definer function.
    op.execute("ALTER TABLE listing_receipts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE listing_receipts FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY read_receipts ON listing_receipts FOR SELECT TO grade_schema
        USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
    """)
    op.execute("""
        CREATE POLICY write_receipts ON listing_receipts FOR INSERT TO grade_schema
        WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
    """)
    op.execute("ALTER TABLE catalog_changes ADD COLUMN held boolean NOT NULL DEFAULT false")
    op.execute("""
        CREATE FUNCTION record_product_hold() RETURNS trigger
        LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            SELECT o.held INTO STRICT NEW.held FROM public.demo_offers o
            WHERE o.store_id=NEW.store_id AND o.sku=NEW.sku;
            RETURN NEW;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION record_product_hold() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER record_product_hold BEFORE INSERT ON catalog_changes
        FOR EACH ROW EXECUTE FUNCTION record_product_hold()
    """)


def publication() -> None:
    op.execute("""
        ALTER TABLE demo_offers
            ADD COLUMN held boolean NOT NULL DEFAULT false,
            ADD COLUMN hold_reason text CHECK(hold_reason IN ('identity','description')),
            ADD COLUMN hold_receipt uuid,
            ADD CHECK((held AND NOT active AND hold_reason IS NOT NULL AND hold_receipt IS NOT NULL)
                OR (NOT held AND hold_reason IS NULL AND hold_receipt IS NULL))
    """)
    # The original change_catalog and change_product paths both update this row.
    op.execute("""
        CREATE FUNCTION prevent_held_publication() RETURNS trigger
        LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            RAISE EXCEPTION 'A held shirt must be released before publication'
                USING ERRCODE='23514',CONSTRAINT='catalog_conflict';
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION prevent_held_publication() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER prevent_held_publication BEFORE UPDATE ON demo_offers
        FOR EACH ROW WHEN (OLD.held AND NEW.active)
        EXECUTE FUNCTION prevent_held_publication()
    """)
    op.execute("""
        CREATE FUNCTION product_held(shop uuid,person uuid,code text) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM public.require_catalog_publisher(shop,person);
            RETURN (SELECT o.held FROM public.demo_offers o
                WHERE o.store_id=shop AND o.sku=code);
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION product_held(uuid,uuid,text) FROM PUBLIC")
    # A page is not locked like lock_product. Read the hold, draft and revision
    # in one snapshot so a concurrent decision cannot produce a mixed row.
    op.execute("""
        CREATE FUNCTION catalog_listing_page(shop uuid,person uuid,after_code text,quota integer)
        RETURNS TABLE(sku text,revision bigint,published_name text,published_cents integer,
                      draft_name text,draft_cents integer,sizes text[],held boolean)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM public.require_catalog_publisher(shop,person);
            RETURN QUERY
            SELECT o.sku,i.revision,CASE WHEN o.active THEN o.name END,
                CASE WHEN o.active THEN o.unit_cents END,i.draft_name,i.draft_cents,o.sizes,o.held
            FROM public.demo_offers o JOIN public.catalog_items i
                ON (i.store_id,i.offer_id)=(o.store_id,o.id)
            WHERE o.store_id=shop AND o.sku<>'ORLA-27'
              AND o.sku COLLATE "C">coalesce(after_code,'')
            ORDER BY o.sku COLLATE "C" LIMIT least(greatest(quota,0),13);
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION catalog_listing_page(uuid,uuid,text,integer) FROM PUBLIC
    """)


def queue() -> None:
    # A single allowlist for rendering and comparison. In particular, no private
    # catalog fields are present, even when the seller has a newer draft.
    op.execute("""
        CREATE FUNCTION listing_document(hostname text,s stores,o demo_offers) RETURNS jsonb
        LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
            SELECT jsonb_build_object('store',jsonb_build_object(
                'id',(s).store_id,'host',hostname,'name',(s).name,'revision',(s).revision
            ),'id',(o).id,'sku',(o).sku,'revision',(o).revision,'name',(o).name,
                'unit_cents',(o).unit_cents,'sizes',(o).sizes,'held',(o).held,
                'reason',(o).hold_reason,'receipt',(o).hold_receipt)
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION listing_document(text,stores,demo_offers) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION listing_page(sid text,person uuid,after_code text) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
            listed jsonb:='[]'::jsonb;
            visible jsonb:='[]'::jsonb;
            last_code text;
            next_code text;
            shop record;
            item record;
        BEGIN
            <<shops>>
            FOR shop IN
                SELECT h.store_id,h.host,h.moderation_epoch FROM public.store_hosts h
                JOIN public.listing_scope a USING(store_id)
                WHERE a.actor=person AND h.active AND h.host ~ '^[a-z0-9-]+[.]localhost$'
                    AND h.host COLLATE "C">=coalesce(split_part(after_code,'/',1),'')
                ORDER BY h.host COLLATE "C"
            LOOP
                PERFORM set_config('app.store_id',shop.store_id::text,true);
                FOR item IN
                    SELECT o.sku,public.listing_document(h.host,s,o) AS target
                    FROM public.demo_offers o JOIN public.stores s USING(store_id)
                    JOIN public.store_hosts h USING(store_id)
                    WHERE o.store_id=shop.store_id AND (o.active OR o.held)
                      AND h.active AND h.host=shop.host AND h.moderation_epoch=shop.moderation_epoch
                      AND o.sku COLLATE "C">CASE WHEN h.host=split_part(after_code,'/',1)
                          THEN split_part(after_code,'/',2) ELSE '' END
                    ORDER BY o.sku COLLATE "C" LIMIT 13
                LOOP
                    IF jsonb_array_length(listed)=12 THEN
                        next_code:=last_code;
                        EXIT shops;
                    END IF;
                    last_code:=shop.host||'/'||item.sku;
                    listed:=listed || item.target;
                    visible:=visible || jsonb_build_object('target',item.target,
                        'epoch',shop.moderation_epoch);
                END LOOP;
            END LOOP shops;
            PERFORM set_config('app.store_id',previous_context,true);
            UPDATE public.moderation_sessions SET visible_listings=visible
            WHERE token=sid AND actor=person;
            RETURN jsonb_build_object('items',listed,'next_after',next_code);
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION listing_page(text,uuid,text) FROM PUBLIC")


def target() -> None:
    op.execute("""
        CREATE FUNCTION listing_target(sid text,person uuid,decision jsonb) RETURNS bigint
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
            wanted jsonb:=decision->'target';
            verb text:=decision->>'action';
            cause text:=decision->>'reason';
            seen bigint;
            shop uuid;
            product uuid;
            hostname text;
            profile public.stores%ROWTYPE;
            matches boolean:=false;
        BEGIN
            IF decision IS DISTINCT FROM jsonb_build_object(
                'action',verb,'reason',cause,'target',wanted) OR (
                    (verb='hold' AND cause IN ('identity','description')
                        AND wanted->'held'='false'::jsonb) OR
                    (verb='release' AND cause='resolved' AND wanted->'held'='true'::jsonb)
                ) IS NOT TRUE THEN RETURN NULL; END IF;

            -- Only parse identifiers after matching the server-rendered page.
            SELECT (v->>'epoch')::bigint INTO seen FROM public.moderation_sessions m
            CROSS JOIN LATERAL jsonb_array_elements(m.visible_listings) v
            WHERE m.token=sid AND m.actor=person AND v->'target'=wanted;
            IF NOT FOUND THEN RETURN NULL; END IF;
            shop:=(wanted#>>'{store,id}')::uuid;
            product:=(wanted->>'id')::uuid;
            hostname:=wanted#>>'{store,host}';

            -- Follow the publication lock order. A concurrent grant change must
            -- first rotate the already locked operator before it can commit.
            PERFORM FROM public.store_hosts h JOIN public.listing_scope a USING(store_id)
            WHERE a.actor=person AND h.store_id=shop AND h.host=hostname AND h.active
                AND h.moderation_epoch=seen FOR SHARE OF h;
            IF NOT FOUND THEN RETURN NULL; END IF;
            PERFORM set_config('app.store_id',shop::text,true);
            SELECT * INTO profile FROM public.stores WHERE store_id=shop FOR SHARE;
            IF FOUND THEN
                PERFORM FROM public.demo_offers o
                WHERE o.store_id=shop AND o.id=product AND (o.active OR o.held)
                  AND public.listing_document(hostname,profile,o)=wanted
                FOR NO KEY UPDATE;
                IF FOUND THEN
                    PERFORM FROM public.catalog_items WHERE store_id=shop AND offer_id=product
                    FOR NO KEY UPDATE;
                    matches:=FOUND;
                END IF;
            END IF;
            PERFORM set_config('app.store_id',previous_context,true);
            IF matches THEN RETURN seen; END IF;
            RETURN NULL;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION listing_target(text,uuid,jsonb) FROM PUBLIC")


def trials() -> None:
    op.execute("""
        CREATE FUNCTION issue_listing(sid text,person uuid,authority bigint,trial uuid,
            proof bytea,intent jsonb) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            after_code text:=intent->>'after';
            decision jsonb:=intent->'decision';
            seen bigint;
        BEGIN
            PERFORM FROM public.moderation_operator(sid) m
            WHERE m.actor=person AND m.generation=authority AND m.credential IS NOT NULL;
            IF NOT FOUND OR trial IS NULL OR proof IS NULL
                OR octet_length(proof) NOT BETWEEN 32 AND 128
                OR NOT EXISTS (SELECT FROM public.listing_scope WHERE actor=person)
                OR intent IS DISTINCT FROM jsonb_build_object(
                    'after',after_code,'decision',decision)
                THEN RETURN false; END IF;
            IF decision<>'null'::jsonb THEN
                IF after_code IS NOT NULL THEN RETURN false; END IF;
                seen:=public.listing_target(sid,person,decision);
                IF seen IS NULL THEN RETURN false; END IF;
            ELSIF after_code IS NOT NULL AND (
                length(after_code)>302 OR length(split_part(after_code,'/',2)) NOT BETWEEN 3 AND 48
                OR after_code COLLATE "C" !~ '^[a-z0-9-]+[.]localhost/[A-Z0-9]+(-[A-Z0-9]+)*$'
            ) THEN RETURN false; END IF;

            INSERT INTO public.listing_trials(token,trial_id,challenge,intent,epoch,expires_at)
            SELECT sid,trial,proof,intent,seen,clock_timestamp()+interval '2 minutes'
            FROM public.moderation_sessions s WHERE s.token=sid AND s.expires_at>clock_timestamp()
            ON CONFLICT(token) DO UPDATE SET trial_id=excluded.trial_id,
                challenge=excluded.challenge,intent=excluded.intent,epoch=excluded.epoch,
                expires_at=excluded.expires_at,taken_by=NULL
            WHERE listing_trials.trial_id<>excluded.trial_id;
            RETURN FOUND;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION issue_listing(text,uuid,bigint,uuid,bytea,jsonb) FROM PUBLIC
    """)
    op.execute("""
        CREATE FUNCTION take_listing(sid text,person uuid,authority bigint,trial uuid)
        RETURNS TABLE(challenge bytea)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM FROM public.moderation_operator(sid) m
            WHERE m.actor=person AND m.generation=authority AND m.credential IS NOT NULL;
            IF NOT FOUND THEN RETURN; END IF;
            RETURN QUERY UPDATE public.listing_trials t
            SET challenge=NULL,taken_by=pg_current_xact_id()
            WHERE t.token=sid AND t.trial_id=trial AND t.challenge IS NOT NULL
              AND t.expires_at>clock_timestamp()
            RETURNING OLD.challenge;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION take_listing(text,uuid,bigint,uuid) FROM PUBLIC")


def finish() -> None:
    op.execute("""
        CREATE FUNCTION finish_listing(sid text,person uuid,authority bigint,trial uuid,
            identifier bytea,prior bigint,observed bigint,intent jsonb) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
            pending public.listing_trials%ROWTYPE;
            owner_key record;
            decision jsonb:=intent->'decision';
            wanted jsonb:=decision->'target';
            verb text:=decision->>'action';
            cause text:=decision->>'reason';
            shop uuid;
            product uuid;
            published record;
        BEGIN
            SELECT m.credential,m.counter INTO owner_key FROM public.moderation_operator(sid) m
            WHERE m.actor=person AND m.generation=authority AND m.credential IS NOT NULL;
            IF NOT FOUND THEN RETURN NULL; END IF;
            DELETE FROM public.listing_trials t
            WHERE t.token=sid AND t.trial_id=trial AND t.taken_by=pg_current_xact_id()
              AND t.expires_at>clock_timestamp() RETURNING * INTO pending;
            IF NOT FOUND OR pending.intent IS DISTINCT FROM intent
              OR owner_key.credential IS DISTINCT FROM identifier
              OR owner_key.counter IS DISTINCT FROM prior
              OR observed IS NULL OR observed NOT BETWEEN 0 AND 4294967295
              OR NOT (observed>prior OR (observed=0 AND prior=0)) THEN RETURN NULL; END IF;

            IF pending.epoch IS NOT NULL THEN
                IF public.listing_target(sid,person,decision) IS DISTINCT FROM pending.epoch
                    THEN RETURN NULL; END IF;
                -- Recheck expiry after all waits for host, profile, offer and draft.
                IF pending.expires_at<=clock_timestamp() OR NOT EXISTS (
                    SELECT FROM public.moderation_sessions s
                    WHERE s.token=sid AND s.expires_at>clock_timestamp()
                ) THEN RETURN NULL; END IF;
                shop:=(wanted#>>'{store,id}')::uuid;
                product:=(wanted->>'id')::uuid;
                PERFORM set_config('app.store_id',shop::text,true);
                INSERT INTO public.listing_receipts(
                    id,actor,store_id,offer_id,revision,action,reason,target,epoch
                ) VALUES(trial,person,shop,product,(wanted->'revision')::bigint,verb,cause,
                    wanted,pending.epoch)
                ON CONFLICT DO NOTHING;
                IF NOT FOUND THEN
                    PERFORM set_config('app.store_id',previous_context,true);
                    RETURN NULL;
                END IF;

                -- Both transitions invalidate seller previews via revise_catalog.
                -- Release leaves the offer inactive until a seller republishes it.
                UPDATE public.demo_offers SET active=false,held=(verb='hold'),
                    hold_reason=CASE WHEN verb='hold' THEN cause END,
                    hold_receipt=CASE WHEN verb='hold' THEN trial END,revision=revision+1
                WHERE store_id=shop AND id=product
                RETURNING name,unit_cents INTO STRICT published;
                IF verb='hold' THEN
                    UPDATE public.catalog_items SET draft_name=published.name,
                        draft_cents=published.unit_cents
                    WHERE store_id=shop AND offer_id=product AND draft_name IS NULL;
                END IF;
                PERFORM set_config('app.store_id',previous_context,true);
            END IF;

            UPDATE public.moderators SET counter=observed WHERE actor=person;
            RETURN public.listing_page(sid,person,intent->>'after');
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION finish_listing(text,uuid,bigint,uuid,bytea,bigint,bigint,jsonb)
        FROM PUBLIC
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve as retenções e os recibos de moderação do catálogo.")
