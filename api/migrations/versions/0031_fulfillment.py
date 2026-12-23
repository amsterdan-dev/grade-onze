"""Separate physical units from financial adjustments and keep a dispatch journal."""

from alembic import op

revision = "0031_fulfillment"
down_revision = "0030_after_release"


def upgrade() -> None:
    tables()
    eligibility()
    load()
    record()
    guards()
    for signature in (
        "fulfillment_shipped(uuid,uuid,uuid)",
        "fulfillment_delivered(uuid,uuid)",
        "fulfillment_scope(uuid,text,uuid)",
        "fulfillment_record(uuid,text,uuid,uuid,text,jsonb,jsonb)",
        "fulfillment_guard()",
        "fulfillment_protect()",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC")


def tables() -> None:
    op.execute("""
        ALTER TABLE direct_cancellations ADD COLUMN cancelled_units integer[]
            NOT NULL DEFAULT '{}' CHECK(cardinality(cancelled_units) IN (0,quantity))
    """)
    op.execute("""
        CREATE TABLE fulfillment_events(
            store_id uuid,kind text CHECK(kind IN ('order','campaign')),ref uuid,
            revision bigint,actor uuid NOT NULL,operation uuid NOT NULL,digest text NOT NULL,
            receipt jsonb NOT NULL,proof text,
            happened_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY(store_id,kind,ref,revision),
            UNIQUE(store_id,actor,operation), UNIQUE(store_id,proof),
            FOREIGN KEY(store_id,actor) REFERENCES members
        )
    """)
    op.execute("""
        CREATE TABLE fulfillment_units(
            store_id uuid,id uuid,kind text NOT NULL,ref uuid NOT NULL,revision bigint NOT NULL,
            order_id uuid NOT NULL,line_id uuid NOT NULL,
            state text NOT NULL CHECK(state IN ('checked','transit','received','missing',
                'request','defect','returned','superseded','ready')),
            item jsonb NOT NULL,
            PRIMARY KEY(store_id,id),
            FOREIGN KEY(store_id,order_id) REFERENCES payment_orders,
            FOREIGN KEY(store_id,kind,ref,revision) REFERENCES fulfillment_events
        )
    """)
    op.execute("""
        CREATE INDEX fulfillment_lines ON fulfillment_units(store_id,order_id,line_id)
    """)
    for table in ("fulfillment_events", "fulfillment_units"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY in_store ON {table} TO grade_schema
            USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
            WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        """)


def eligibility() -> None:
    op.execute("""
        CREATE FUNCTION fulfillment_shipped(shop uuid,ord uuid,part uuid)
        RETURNS integer LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path=pg_catalog,pg_temp AS $$
            SELECT CASE WHEN bool_or(u.kind='campaign') THEN 1 ELSE count(*)::integer END
            FROM public.fulfillment_units u
            WHERE u.store_id=shop AND u.order_id=ord AND u.line_id=part
            AND u.state IN ('transit','received','missing','defect','request')
        $$
    """)
    op.execute("""
        CREATE FUNCTION fulfillment_delivered(shop uuid,ord uuid)
        RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path=pg_catalog,pg_temp AS $$
            WITH expected AS (
                SELECT a.line_id,a.quantity-a.cancelled AS due
                FROM public.stock_allocations a
                WHERE a.store_id=shop AND a.order_id=ord AND a.state='committed'
                    AND a.quantity>a.cancelled
                UNION ALL
                SELECT l.id,CASE WHEN l.group_name='kit' THEN 3 ELSE 1 END
                FROM public.team_lines l JOIN public.team_orders t USING(store_id,order_id)
                WHERE l.store_id=shop AND l.order_id=ord AND t.paid_at IS NOT NULL
                    AND NOT EXISTS(SELECT FROM public.team_cancellations c
                        WHERE c.store_id=shop AND c.order_id=ord AND c.line_id=l.id)
            )
            SELECT coalesce(bool_and(due=(SELECT count(*) FROM public.fulfillment_units u
                WHERE u.store_id=shop AND u.order_id=ord AND u.line_id=e.line_id
                  AND u.state='received')),false) FROM expected e
        $$
    """)


def load() -> None:
    op.execute("""
        CREATE FUNCTION fulfillment_scope(shop uuid,scope text,target uuid)
        RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
        SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            person uuid;
            manager boolean;
            delivery text;
            members uuid[];
            parts jsonb;
            units jsonb;
            events jsonb;
            version bigint;
        BEGIN
            person:=public.require_campaign_actor(shop);
            manager:=public.campaign_editor(shop,person);
            IF scope='order' THEN
                SELECT d.details->>'delivery',ARRAY[d.id] INTO delivery,members
                FROM public.direct_orders d WHERE d.store_id=shop AND d.id=target
                  AND (manager OR d.actor=person) FOR NO KEY UPDATE;
            ELSIF scope='campaign' THEN
                PERFORM FROM public.campaigns c
                WHERE c.store_id=shop AND c.id=target FOR NO KEY UPDATE;
                IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
                delivery:='choice';
                SELECT array_agg(o.order_id) INTO members FROM public.team_orders o
                JOIN public.campaign_members m ON m.store_id=o.store_id AND m.id=o.member_id
                    AND m.campaign_id=o.campaign_id
                WHERE o.store_id=shop AND o.campaign_id=target AND (manager OR m.actor=person);
            END IF;
            IF members IS NULL THEN RAISE insufficient_privilege; END IF;
            PERFORM FROM public.payment_orders p WHERE p.store_id=shop
              AND p.order_id=ANY(members) ORDER BY p.order_id FOR NO KEY UPDATE;

            IF scope='order' THEN
                SELECT jsonb_agg(jsonb_build_object(
                    'order_id',o.id,'owner',o.actor,'line',a.line_id,'quantity',a.quantity,
                    'cancelled',a.cancelled,'component',a.sku,'size',a.size,
                    'cancelled_units',ARRAY(SELECT unnest(dc.cancelled_units)
                        FROM public.direct_cancellations dc WHERE dc.store_id=shop
                        AND dc.order_id=o.id AND dc.line_id=a.line_id),
                    'name',coalesce(item->>'print',item->>'name'),
                    'allowed',a.state='committed' AND p.suspension IS NULL
                        AND NOT EXISTS(SELECT FROM public.payment_movements v
                            WHERE v.store_id=shop AND v.order_id=target
                            GROUP BY v.order_id HAVING sum(CASE v.action
                                 WHEN 'dispute' THEN v.amount WHEN 'release_dispute'
                                 THEN -v.amount ELSE 0 END)>0)
                    ) ORDER BY pos) INTO parts
                FROM public.direct_orders o JOIN public.payment_orders p
                    ON p.store_id=o.store_id AND p.order_id=o.id
                CROSS JOIN LATERAL jsonb_array_elements(o.details->'lines')
                    WITH ORDINALITY AS j(item,pos)
                JOIN public.stock_allocations a ON a.store_id=o.store_id AND a.order_id=o.id
                    AND a.line_id=(item->>'id')::uuid
                WHERE o.store_id=shop AND o.id=target;
            ELSE
                SELECT jsonb_agg(jsonb_build_object(
                    'id',item->>'id','order_id',o.order_id,'owner',p.actor,
                    'factory_id',f.id,'factory_revision',f.revision,
                    'line',l.id,'component',item->>'component','size',item->>'size',
                    'quantity',1,'cancelled',CASE WHEN x.line_id IS NULL THEN 0 ELSE 1 END,
                    'name',concat(item->>'name',' ',item->>'number'),
                    'origin',item->'origin','proof_id',item->>'proof_id',
                    'art_revision',item->'art_revision',
                    'allowed',f.state='authorized' AND c.phase='released'
                        AND c.grid_revision=f.grid_revision AND p.suspension IS NULL
                        AND item->>'state' IN ('finished','reused')
                        AND x.line_id IS NULL AND o.paid_at IS NOT NULL
                ) ORDER BY pos) INTO parts
                FROM public.factory_orders f
                JOIN public.campaigns c ON c.id=f.campaign_id AND c.store_id=f.store_id
                CROSS JOIN LATERAL jsonb_array_elements(f.pieces) WITH ORDINALITY AS j(item,pos)
                JOIN public.team_lines l ON l.store_id=f.store_id AND l.id=(item->>'line')::uuid
                JOIN public.team_orders o ON o.store_id=l.store_id AND o.order_id=l.order_id
                    AND o.campaign_id=f.campaign_id
                JOIN public.payment_orders p ON p.store_id=o.store_id AND p.order_id=o.order_id
                LEFT JOIN public.team_cancellations x ON x.store_id=o.store_id
                    AND x.order_id=o.order_id AND x.line_id=l.id
                WHERE f.store_id=shop AND f.campaign_id=target AND o.order_id=ANY(members)
                    AND (item->>'state'<>'retired' OR (x.line_id IS NOT NULL AND
                        EXISTS(SELECT FROM public.fulfillment_units recorded
                            WHERE recorded.store_id=shop AND recorded.id=(item->>'id')::uuid)));
            END IF;
            SELECT coalesce(jsonb_agg(u.item ORDER BY u.revision,u.id),'[]'::jsonb) INTO units
            FROM public.fulfillment_units u WHERE u.store_id=shop AND u.kind=scope AND u.ref=target
                AND u.order_id=ANY(members);
            SELECT coalesce(max(e.revision),0) INTO version FROM public.fulfillment_events e
                WHERE e.store_id=shop AND e.kind=scope AND e.ref=target;
            SELECT coalesce(jsonb_agg(e.receipt||jsonb_build_object(
                'actor',CASE WHEN manager OR e.actor=person THEN e.actor END,
                'operation',CASE WHEN e.actor=person THEN e.operation END,
                'digest',CASE WHEN e.actor=person THEN e.digest END,
                'at',e.happened_at,'pieces',visible.ids,
                'reason',CASE WHEN manager THEN e.receipt->>'reason' END,
                'cents',CASE WHEN manager THEN e.receipt->'cents' END
            ) ORDER BY e.revision),'[]'::jsonb) INTO events
            FROM public.fulfillment_events e CROSS JOIN LATERAL (
                SELECT jsonb_agg(u.id ORDER BY n) AS ids FROM public.fulfillment_units u
                JOIN jsonb_array_elements_text(e.receipt->'pieces') WITH ORDINALITY AS ids(part,n)
                    ON u.id=part::uuid
                WHERE u.store_id=shop AND u.kind=scope AND u.ref=target
                    AND u.order_id=ANY(members)
            ) visible
            WHERE e.store_id=shop AND e.kind=scope AND e.ref=target AND visible.ids IS NOT NULL;
            RETURN jsonb_build_object('actor',person,'editor',manager,'delivery',delivery,
                'revision',version,'lines',coalesce(parts,'[]'::jsonb),'prior',units,
                'events',events);
        END $$
    """)


def record() -> None:
    op.execute("""
        CREATE FUNCTION fulfillment_record(shop uuid,scope text,target uuid,command uuid,
            fingerprint text,entry jsonb,changed jsonb)
        RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            snapshot jsonb;
            person uuid;
            rev bigint;
            unit jsonb;
            verb text;
        BEGIN
            snapshot:=public.fulfillment_scope(shop,scope,target);
            person:=(snapshot->>'actor')::uuid;
            rev:=(snapshot->>'revision')::bigint+1;
            verb:=entry->>'action';
            IF NOT (snapshot->>'editor')::boolean AND verb NOT IN (
                'receive','missing','defect','request') THEN RAISE insufficient_privilege; END IF;
            IF rev IS DISTINCT FROM (entry->>'revision')::bigint OR
               jsonb_array_length(changed)=0 THEN RAISE check_violation; END IF;
            INSERT INTO public.fulfillment_events(store_id,kind,ref,revision,actor,operation,
                digest,receipt,proof)
            VALUES(shop,scope,target,rev,person,command,fingerprint,entry,entry->>'proof');
            FOR unit IN SELECT * FROM jsonb_array_elements(changed) LOOP
                IF NOT EXISTS(SELECT FROM jsonb_array_elements(snapshot->'lines') item
                  WHERE item->>'order_id'=unit->>'order_id' AND item->>'line'=unit->>'line'
                    AND item->>'component'=unit->>'component'
                    AND (verb NOT IN ('check','ship','pickup','replace','exchange')
                        OR (item->>'allowed')::boolean))
                THEN RAISE insufficient_privilege; END IF;
                IF NOT (snapshot->>'editor')::boolean AND NOT EXISTS(
                    SELECT FROM public.fulfillment_units u WHERE u.store_id=shop
                      AND u.id=(unit->>'id')::uuid AND u.item->>'owner'=person::text
                      AND (u.item-'state'-'allowed')=(unit-'state'-'allowed')
                      AND ((verb='receive' AND u.state IN ('transit','missing')
                            AND u.item->>'shipment'=entry->>'shipment'
                            AND unit->>'state'='received')
                        OR (verb='missing' AND u.state='transit' AND unit->>'state'='missing')
                        OR (verb IN ('defect','request') AND u.state='received'
                            AND unit->>'state'=verb)))
                THEN RAISE insufficient_privilege; END IF;
                INSERT INTO public.fulfillment_units(store_id,id,kind,ref,revision,
                    order_id,line_id,state,item)
                VALUES(shop,(unit->>'id')::uuid,scope,target,rev,(unit->>'order_id')::uuid,
                    (unit->>'line')::uuid,unit->>'state',unit)
                ON CONFLICT(store_id,id) DO UPDATE SET
                    state=excluded.state,item=excluded.item,revision=excluded.revision
                WHERE fulfillment_units.order_id=excluded.order_id
                    AND fulfillment_units.line_id=excluded.line_id
                    AND fulfillment_units.kind=excluded.kind AND fulfillment_units.ref=excluded.ref;
                IF NOT FOUND THEN RAISE check_violation; END IF;
            END LOOP;
        END $$
    """)


def guards() -> None:
    op.execute("""
        CREATE FUNCTION fulfillment_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
        SET search_path=pg_catalog,pg_temp AS $$
        DECLARE shipped integer;
        BEGIN
            PERFORM FROM public.payment_orders p WHERE p.store_id=NEW.store_id
                AND p.order_id=NEW.order_id FOR NO KEY UPDATE;
            shipped:=public.fulfillment_shipped(NEW.store_id,NEW.order_id,NEW.line_id);
            IF TG_TABLE_NAME='team_cancellations' THEN
                IF shipped>0 THEN RAISE check_violation; END IF;
            ELSIF EXISTS(SELECT FROM public.stock_allocations a
                WHERE a.store_id=NEW.store_id AND a.order_id=NEW.order_id
                AND a.line_id=NEW.line_id AND a.cancelled+NEW.quantity+shipped>a.quantity)
            THEN RAISE check_violation;
            ELSE
                -- Legacy cancellations preceded all physical identities. Reserve the highest
                -- ordinals for them, then prefer a returned unit over unsent units.
                NEW.cancelled_units:=ARRAY(
                    SELECT n FROM public.stock_allocations a
                    CROSS JOIN LATERAL generate_series(1,a.quantity) n
                    LEFT JOIN public.fulfillment_units u
                      ON u.store_id=a.store_id AND u.order_id=a.order_id
                      AND u.line_id=a.line_id AND (u.item->>'unit')::integer=n
                      AND u.state<>'superseded'
                    WHERE a.store_id=NEW.store_id AND a.order_id=NEW.order_id
                      AND a.line_id=NEW.line_id
                      AND (u.id IS NULL OR u.state IN ('ready','checked','returned'))
                      AND NOT EXISTS(SELECT FROM public.direct_cancellations dc
                        WHERE dc.store_id=a.store_id AND dc.order_id=a.order_id
                          AND dc.line_id=a.line_id AND n=ANY(dc.cancelled_units))
                      AND n<=a.quantity-(SELECT coalesce(sum(dc.quantity),0)
                        FROM public.direct_cancellations dc WHERE dc.store_id=a.store_id
                          AND dc.order_id=a.order_id AND dc.line_id=a.line_id
                          AND cardinality(dc.cancelled_units)=0)
                    ORDER BY coalesce(u.state='returned',false) DESC,n DESC LIMIT NEW.quantity);
                IF cardinality(NEW.cancelled_units)<>NEW.quantity THEN
                    RAISE check_violation;
                END IF;
            END IF;
            RETURN NEW;
        END $$
    """)
    for table in ("direct_cancellations", "team_cancellations"):
        op.execute(f"""
            CREATE TRIGGER protect_delivery BEFORE INSERT ON {table}
            FOR EACH ROW EXECUTE FUNCTION fulfillment_guard()
        """)
    op.execute("""
        CREATE FUNCTION fulfillment_protect() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
        SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            IF EXISTS(SELECT FROM public.fulfillment_units u
                WHERE u.store_id=NEW.store_id AND u.kind='campaign' AND u.ref=NEW.campaign_id
                  AND u.item->>'source' IS NULL AND u.state NOT IN ('ready','checked')
                  AND NOT EXISTS(SELECT FROM public.team_cancellations c
                    WHERE c.store_id=u.store_id AND c.order_id=u.order_id AND c.line_id=u.line_id)
                  AND NOT EXISTS(SELECT FROM jsonb_array_elements(NEW.pieces) item
                    WHERE item->>'id'=u.id::text
                      AND item->>'state' IN ('finished','held','reused')))
            THEN RAISE check_violation; END IF;
            RETURN NEW;
        END $$
    """)
    op.execute("""
        CREATE TRIGGER preserve_dispatched BEFORE UPDATE OF pieces ON factory_orders
        FOR EACH ROW EXECUTE FUNCTION fulfillment_protect()
    """)
