"""One original order per stable lot. Keep the origin of every physical piece."""

from alembic import op

revision = "0029_factory"
down_revision = "0028_artwork"


def upgrade() -> None:
    op.execute("ALTER TABLE campaigns DROP CONSTRAINT campaigns_phase_check")
    op.execute("""
        ALTER TABLE campaigns ADD CONSTRAINT campaigns_phase_check
        CHECK(phase IN ('draft','open','review','released','refunding','cancelled'))
    """)
    op.execute("""
        CREATE TABLE factory_orders(
            store_id uuid,campaign_id uuid,id uuid NOT NULL,
            revision integer NOT NULL CHECK(revision>0),
            grid_revision bigint NOT NULL,
            state text NOT NULL CHECK(state IN ('authorized','suspended')),
            compensated boolean NOT NULL DEFAULT false,
            pieces jsonb NOT NULL CHECK(jsonb_typeof(pieces)='array'
                AND jsonb_array_length(pieces)>0),
            PRIMARY KEY(store_id,campaign_id), UNIQUE(store_id,id),
            FOREIGN KEY(store_id,campaign_id) REFERENCES campaigns
        )
    """)
    op.execute("""
        CREATE TABLE factory_events(
            store_id uuid,campaign_id uuid, seq bigint GENERATED ALWAYS AS IDENTITY,
            actor uuid, operation uuid NOT NULL,
            happened_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            revision integer NOT NULL,action text NOT NULL,
            pieces jsonb NOT NULL,reason text NOT NULL,cents bigint NOT NULL CHECK(cents>=0),
            receipt jsonb NOT NULL, snapshot jsonb,
            PRIMARY KEY(store_id,campaign_id,seq),
            UNIQUE(store_id,actor,operation),
            FOREIGN KEY(store_id,campaign_id) REFERENCES factory_orders,
            FOREIGN KEY(store_id,actor) REFERENCES members
        )
    """)
    for table in ("factory_orders", "factory_events"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY in_store ON {table} TO grade_schema
            USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
            WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        """)
    access()
    record()
    interruptions()
    for signature in (
        "factory_revision(uuid,uuid)",
        "factory_read(uuid,uuid,uuid)",
        "factory_record(uuid,uuid,uuid,jsonb,jsonb,jsonb)",
        "factory_interrupt()",
        "protect_material()",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC")


def access() -> None:
    op.execute("""
        CREATE FUNCTION factory_revision(shop uuid,campaign uuid)
        RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid;
        BEGIN
            person:=public.require_campaign_actor(shop);
            IF NOT EXISTS (SELECT FROM public.campaigns c WHERE c.store_id=shop
                AND c.id=campaign AND c.captain=person) THEN
                PERFORM public.require_catalog_publisher(shop,person);
            END IF;
            RETURN coalesce((SELECT o.revision FROM public.factory_orders o
                WHERE o.store_id=shop AND o.campaign_id=campaign),0);
        END $$
    """)
    op.execute("""
        CREATE FUNCTION factory_read(shop uuid,campaign uuid,command uuid)
        RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid; result jsonb;
        BEGIN
            person:=public.require_campaign_actor(shop);
            PERFORM public.require_catalog_publisher(shop,person);
            IF command IS NOT NULL THEN
                SELECT e.receipt INTO result FROM public.factory_events e
                    WHERE e.store_id=shop AND e.campaign_id=campaign
                    AND e.actor=person AND e.operation=command;
                RETURN result;
            END IF;
            RETURN jsonb_build_object(
                'names',coalesce((SELECT jsonb_object_agg(m.id,m.choices->>'name')
                    FROM public.campaign_members m WHERE m.store_id=shop AND m.campaign_id=campaign
                    AND m.choices ? 'name'),'{}'::jsonb),
                'lot',(SELECT jsonb_build_object('order_id',o.id,'revision',o.revision,
                    'grid_revision',o.grid_revision,'state',o.state,'pieces',o.pieces)
                    FROM public.factory_orders o WHERE o.store_id=shop AND o.campaign_id=campaign),
                'events',coalesce((SELECT jsonb_agg(jsonb_build_object(
                    'at',e.happened_at,'actor',coalesce(e.actor::text,'Sistema'),'action',e.action,
                    'revision',e.revision,'pieces',e.pieces,'cents',e.cents,'reason',e.reason)
                    ORDER BY e.seq) FROM public.factory_events e
                    WHERE e.store_id=shop AND e.campaign_id=campaign),'[]'::jsonb));
        END $$
    """)


def record() -> None:
    op.execute("""
        CREATE FUNCTION factory_record(shop uuid,campaign uuid,command uuid,
            request_data jsonb,reply jsonb,lot jsonb)
        RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid; verb text; rev integer; grid bigint; target uuid; was text;
        BEGIN
            person:=public.require_campaign_actor(shop);
            PERFORM public.require_catalog_publisher(shop,person);
            verb:=request_data->>'action';
            target:=(lot->>'order_id')::uuid;
            rev:=(lot->>'revision')::integer;
            grid:=(request_data->>'grid_revision')::bigint;
            SELECT phase INTO was FROM public.campaigns c
                WHERE c.store_id=shop AND c.id=campaign AND c.grid_revision=grid FOR NO KEY UPDATE;
            IF NOT FOUND OR was NOT IN ('review','released') THEN RAISE check_violation; END IF;
            IF verb='release' THEN
                IF was<>'review' OR rev<>1 OR lot->>'state'<>'authorized'
                    THEN RAISE check_violation; END IF;
                INSERT INTO public.factory_orders(store_id,campaign_id,id,revision,
                    grid_revision,state,pieces)
                VALUES(shop,campaign,target,rev,grid,'authorized',lot->'pieces');
                UPDATE public.campaigns SET phase='released' WHERE store_id=shop AND id=campaign;
            ELSE
                IF was<>'released' THEN RAISE check_violation; END IF;
                UPDATE public.factory_orders o SET state=lot->>'state',pieces=lot->'pieces',
                    revision=rev,grid_revision=(lot->>'grid_revision')::bigint,
                    compensated=(verb='compensate')
                WHERE o.store_id=shop AND o.campaign_id=campaign AND o.id=target
                    AND o.revision=(request_data->>'revision')::integer AND NOT o.compensated
                    AND rev=o.revision+(verb='resume')::integer
                    AND ((o.state='authorized' AND verb IN ('suspend','start','finish'))
                    OR (o.state='suspended' AND verb IN (
                        'remake','uncut','reuse','resume','compensate')));
                IF NOT FOUND THEN RAISE check_violation; END IF;
                IF verb='compensate' THEN
                    UPDATE public.campaigns SET phase='refunding'
                    WHERE store_id=shop AND id=campaign AND rules->>'policy'='joint_refund';
                    IF NOT FOUND THEN RAISE check_violation; END IF;
                END IF;
            END IF;
            INSERT INTO public.factory_events(store_id,campaign_id,actor,operation,revision,
                action,pieces,reason,cents,receipt,snapshot)
            VALUES(shop,campaign,person,command,rev,verb,request_data->'pieces',
                coalesce(request_data->>'reason',''),coalesce((request_data->>'cents')::bigint,0),
                reply,CASE WHEN verb IN ('release','resume') THEN lot END);
        END $$
    """)


def interruptions() -> None:
    op.execute("""
        CREATE FUNCTION factory_interrupt() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE campaign uuid; person uuid; why text; rev integer;
        BEGIN
            IF TG_TABLE_NAME='artwork_records' THEN
                IF NEW.receipt->>'action'<>'publish' THEN RETURN NEW; END IF;
                campaign:=NEW.campaign_id;
                person:=NEW.actor;
                why:='A criação publicou outra arte.';
            ELSE
                SELECT t.campaign_id INTO campaign FROM public.team_orders t
                    WHERE t.store_id=NEW.store_id AND t.order_id=NEW.order_id;
                IF NOT FOUND THEN RETURN NEW; END IF;
                why:='Ajuste ou contestação em uma compra do time.';
            END IF;
            PERFORM 1 FROM public.campaigns c WHERE c.id=campaign AND c.store_id=NEW.store_id
                AND c.phase='released' FOR NO KEY UPDATE;
            IF NOT FOUND THEN RETURN NEW; END IF;
            UPDATE public.factory_orders o SET state='suspended',pieces=(
                SELECT jsonb_agg(CASE WHEN p->>'state' IN ('started','finished','reused')
                    THEN p||jsonb_build_object('state','held','previous',p->>'state') ELSE p END
                    ORDER BY n)
                FROM jsonb_array_elements(o.pieces) WITH ORDINALITY AS items(p,n))
            WHERE o.store_id=NEW.store_id AND o.campaign_id=campaign
                AND (o.state='authorized' OR o.pieces @> '[{"state":"reused"}]'::jsonb)
            RETURNING revision INTO rev;
            IF FOUND THEN
                INSERT INTO public.factory_events(store_id,campaign_id,actor,operation,revision,
                    action,pieces,reason,cents,receipt)
                    VALUES(NEW.store_id,campaign,person,gen_random_uuid(),rev,'suspend',
                        '[]'::jsonb,why,0,'{}'::jsonb);
            END IF;
            RETURN NEW;
        END $$
    """)
    for table in ("artwork_records", "payment_adjustments", "payment_movements"):
        guard = "WHEN (NEW.action='dispute')" if table == "payment_movements" else ""
        op.execute(f"""
            CREATE TRIGGER stop_bench AFTER INSERT ON {table} FOR EACH ROW
            {guard} EXECUTE FUNCTION factory_interrupt()
        """)
    op.execute("""
        CREATE FUNCTION protect_material() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            IF EXISTS(SELECT FROM public.factory_orders o WHERE o.store_id=OLD.store_id
                      AND o.campaign_id=OLD.campaign_id AND NOT o.compensated)
            THEN RAISE check_violation; END IF;
            RETURN OLD;
        END $$
    """)
    op.execute("""
        CREATE TRIGGER prevent_waste BEFORE DELETE ON capacity_reservations
        FOR EACH ROW EXECUTE FUNCTION protect_material()
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve as provas e as ordens. Use migração corretiva ou restauração.")
