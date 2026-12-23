"""Isolated sessions and per-order grants for the central support desk."""

from alembic import op

revision = "0033_support"
down_revision = "0032_settlements"


def upgrade() -> None:
    tables()
    numbering()
    sessions()
    directory()
    journal()
    incident()
    for sig in (
        "support_number()",
        "support_revoke()",
        "support_candidate(text,text)",
        "support_start(text,text,uuid,text,text,text,text)",
        "support_end(text)",
        "support_user(text)",
        "support_proof(text)",
        "support_directory(text,uuid,uuid)",
        "support_target(text,uuid,uuid)",
        "support_replay(text,uuid,uuid,uuid,jsonb)",
        "support_record(text,uuid,uuid,uuid,jsonb)",
        "support_detail(text,uuid,uuid)",
        "support_cancel(text,uuid,uuid,uuid,integer,uuid)",
        "support_incident(text,uuid,jsonb)",
        "support_permit(uuid,uuid,boolean)",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC")


def tables() -> None:
    op.execute("""
        CREATE TABLE support_agents(
            actor uuid PRIMARY KEY, email text UNIQUE NOT NULL CHECK(right(email,5)='.test'),
            password_hash text NOT NULL CHECK(starts_with(password_hash,'$argon2id$v=19$')),
            active boolean NOT NULL DEFAULT true
        )
    """)
    op.execute("""
        CREATE TABLE support_roster(
            store_id uuid PRIMARY KEY REFERENCES store_hosts,
            agent uuid NOT NULL REFERENCES support_agents, active boolean NOT NULL DEFAULT true
        )
    """)
    op.execute("""
        CREATE TABLE support_sessions(
            sid text PRIMARY KEY CHECK(sid ~ '^[a-f0-9]{64}$'),
            store_id uuid REFERENCES store_hosts,actor uuid NOT NULL,
            csrf text NOT NULL CHECK(length(csrf)>=32),
            expires_at timestamptz NOT NULL DEFAULT clock_timestamp()+interval '15 minutes'
        )
    """)
    op.execute("""
        CREATE TABLE support_counters(
            store_id uuid PRIMARY KEY REFERENCES store_hosts, value bigint NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE support_numbers(
            store_id uuid,order_id uuid,number bigint NOT NULL,
            PRIMARY KEY(store_id,order_id), UNIQUE(store_id,number),
            FOREIGN KEY(store_id,order_id) REFERENCES direct_orders
        )
    """)
    op.execute("""
        CREATE TABLE support_cases(
            store_id uuid,order_id uuid,id uuid,
            PRIMARY KEY(store_id,order_id,id),agent uuid NOT NULL REFERENCES support_agents,
            topic text NOT NULL CHECK(topic IN ('missing','defect','payment','return','other')),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            resolved_at timestamptz,
            FOREIGN KEY(store_id,order_id) REFERENCES direct_orders
        )
    """)
    op.execute(
        "CREATE UNIQUE INDEX support_pending ON support_cases(store_id,order_id)"
        " WHERE resolved_at IS NULL"
    )
    op.execute("""
        CREATE TABLE support_access(
            store_id uuid,order_id uuid,case_id uuid,
              sid text REFERENCES support_sessions ON DELETE CASCADE,
            expires_at timestamptz NOT NULL,
            PRIMARY KEY(store_id,order_id,case_id,sid),
            FOREIGN KEY(store_id,order_id,case_id) REFERENCES support_cases
        )
    """)
    op.execute("""
        CREATE TABLE support_events(
            store_id uuid,order_id uuid,actor uuid,operation uuid,case_id uuid,
            sequence_no bigint GENERATED ALWAYS AS IDENTITY,
            transaction_id xid8 NOT NULL DEFAULT pg_current_xact_id(),
            at timestamptz NOT NULL DEFAULT clock_timestamp(), action text NOT NULL,
            details jsonb NOT NULL CHECK(NOT (details ? 'password')),
            PRIMARY KEY(store_id,actor,operation),
            FOREIGN KEY(store_id,order_id) REFERENCES direct_orders,
            FOREIGN KEY(store_id,order_id,case_id) REFERENCES support_cases
        )
    """)
    op.execute("CREATE INDEX support_history ON support_events(store_id,order_id,sequence_no)")
    op.execute("""
        CREATE TABLE support_ratings(
            store_id uuid,order_id uuid,stars smallint NOT NULL CHECK(stars BETWEEN 1 AND 5),
            PRIMARY KEY(store_id,order_id),FOREIGN KEY(store_id,order_id) REFERENCES direct_orders
        )
    """)
    for table in (
        "support_agents",
        "support_sessions",
        "support_roster",
        "support_counters",
        "support_numbers",
        "support_cases",
        "support_access",
        "support_events",
        "support_ratings",
    ):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        check = (
            "true"
            if table in {"support_agents", "support_sessions", "support_roster"}
            else ("store_id=nullif(current_setting('app.store_id',true),'')::uuid")
        )
        op.execute(
            f"CREATE POLICY isolated ON {table} TO grade_schema"
            f" USING ({check}) WITH CHECK ({check})"
        )


def numbering() -> None:
    # A local reference is unique only within a seller. Always bind the store first.
    op.execute("""
        DO $body$
        DECLARE shop uuid;
        BEGIN
          FOR shop IN SELECT store_id FROM store_hosts LOOP
            PERFORM set_config('app.store_id',shop::text,true);
            INSERT INTO support_numbers
              SELECT shop,id,41+row_number() OVER(ORDER BY created_at,id)
              FROM direct_orders WHERE store_id=shop;
            INSERT INTO support_counters VALUES(shop,
              (SELECT coalesce(max(number),41) FROM support_numbers WHERE store_id=shop));
          END LOOP;
        END $body$
    """)
    op.execute("""
        CREATE FUNCTION support_number() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE issued bigint;
        BEGIN
            INSERT INTO public.support_counters VALUES(NEW.store_id,42)
            ON CONFLICT(store_id) DO UPDATE SET value=public.support_counters.value+1
            RETURNING value INTO issued;
            INSERT INTO public.support_numbers VALUES(NEW.store_id,NEW.id,issued);
            RETURN NEW;
        END $$
    """)
    op.execute(
        "CREATE TRIGGER number_receipt AFTER INSERT ON direct_orders"
        " FOR EACH ROW EXECUTE FUNCTION support_number()"
    )


def sessions() -> None:
    op.execute("""
        CREATE FUNCTION support_revoke() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
          IF TG_TABLE_NAME='support_agents' THEN
            DELETE FROM public.support_sessions WHERE actor=OLD.actor AND store_id IS NULL;
          ELSIF TG_TABLE_NAME='support_roster' THEN
            DELETE FROM public.support_sessions WHERE actor=OLD.agent AND store_id IS NULL;
          ELSIF TG_TABLE_NAME='store_hosts' THEN
            DELETE FROM public.support_sessions WHERE store_id=OLD.store_id OR
                (store_id IS NULL AND actor IN (
                    SELECT agent FROM public.support_roster WHERE store_id=OLD.store_id));
          ELSE
            DELETE FROM public.support_sessions WHERE store_id=OLD.store_id AND actor=OLD.actor;
          END IF;
          RETURN OLD;
        END $$
    """)
    for table, columns in (
        ("members", "active,password_hash,email"),
        ("demo_buyers", "active"),
        ("store_hosts", "active,suspension_reason"),
        ("support_agents", "active,password_hash,email"),
        ("support_roster", "agent,active"),
    ):
        op.execute(f"""CREATE TRIGGER revoke_support AFTER UPDATE OF {columns} OR DELETE ON {table}
                  FOR EACH ROW EXECUTE FUNCTION support_revoke()""")
    op.execute("""
        CREATE FUNCTION support_candidate(target text,mail text) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid;shop uuid; proof text;
        BEGIN
          IF target IS NULL THEN
            SELECT actor,password_hash INTO person,proof FROM public.support_agents
              WHERE email=mail AND active FOR SHARE;
          ELSE
            SELECT store_id INTO shop FROM public.store_hosts
             WHERE host=target AND (active OR suspension_reason='commercial') FOR SHARE;
            IF NOT FOUND THEN RETURN '{}'::jsonb; END IF;
            PERFORM set_config('app.store_id',shop::text,true);
            SELECT m.actor,m.password_hash INTO person,proof FROM public.members m
             JOIN public.demo_buyers b USING(store_id,actor)
             WHERE m.store_id=shop AND m.email=mail AND m.active AND b.active FOR SHARE OF m,b;
          END IF;
          IF person IS NULL THEN RETURN '{}'::jsonb; END IF;
          RETURN jsonb_build_object('actor',person,'proof',proof,'store',shop);
        END $$
    """)
    op.execute("""
        CREATE FUNCTION support_user(session_key text) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE s public.support_sessions%ROWTYPE; target text;
        BEGIN
            SELECT * INTO s FROM public.support_sessions WHERE sid=session_key
                AND expires_at>clock_timestamp() FOR SHARE;
            IF NOT FOUND THEN RETURN NULL; END IF;
            IF s.store_id IS NULL THEN
                PERFORM FROM public.support_agents WHERE actor=s.actor AND active FOR SHARE;
                IF NOT FOUND THEN RETURN NULL; END IF;
            ELSE
                PERFORM set_config('app.store_id',s.store_id::text,true);
                SELECT h.host INTO target FROM public.members m
                   JOIN public.demo_buyers b USING(store_id,actor)
                JOIN public.store_hosts h USING(store_id)
                WHERE m.store_id=s.store_id AND m.actor=s.actor AND m.active AND b.active
                  AND (h.active OR h.suspension_reason='commercial') FOR SHARE OF h,m,b;
                IF NOT FOUND THEN RETURN NULL; END IF;
            END IF;
            RETURN jsonb_build_object('role',CASE WHEN target IS NULL THEN 'agent' ELSE 'buyer' END,
                                       'host',target,'csrf',s.csrf,'expires_at',s.expires_at);
        END $$
    """)
    op.execute("""
        CREATE FUNCTION support_start(target text,mail text,person uuid,encoded text,
            session_key text,proof text,previous text) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE account jsonb;
        BEGIN
            account:=public.support_candidate(target,mail);
            IF person IS NULL OR encoded IS NULL
               OR (account->>'actor')::uuid IS DISTINCT FROM person
               OR account->>'proof' IS DISTINCT FROM encoded
                  THEN RAISE insufficient_privilege; END IF;
            DELETE FROM public.support_sessions WHERE sid=previous OR expires_at<=clock_timestamp();
            INSERT INTO public.support_sessions(sid,store_id,actor,csrf)
              VALUES(session_key,(account->>'store')::uuid,person,proof);
            RETURN public.support_user(session_key);
        END $$
    """)
    op.execute("""
        CREATE FUNCTION support_proof(session_key text) RETURNS text
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
          SELECT a.password_hash FROM public.support_sessions s
             JOIN public.support_agents a USING(actor)
          WHERE s.sid=session_key AND s.store_id IS NULL
             AND s.expires_at>clock_timestamp() AND a.active
        $$
    """)
    op.execute("""
        CREATE FUNCTION support_end(session_key text) RETURNS void
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            DELETE FROM public.support_sessions WHERE sid=session_key
        $$
    """)


def directory() -> None:
    op.execute("""
        CREATE FUNCTION support_directory(session_key text,target uuid,requested uuid)
        RETURNS SETOF jsonb LANGUAGE plpgsql SECURITY DEFINER
           SET search_path=pg_catalog,pg_temp AS $$
        DECLARE s public.support_sessions%ROWTYPE; shop uuid; staff boolean;
        BEGIN
          IF public.support_user(session_key) IS NULL THEN RETURN; END IF;
          SELECT * INTO s FROM public.support_sessions WHERE sid=session_key;
          staff:=s.store_id IS NULL;
          FOR shop IN SELECT r.store_id FROM public.support_roster r
            WHERE r.active AND ((staff AND r.agent=s.actor) OR r.store_id=s.store_id)
              AND (target IS NULL OR target=r.store_id) ORDER BY r.store_id FOR SHARE LOOP
            PERFORM set_config('app.store_id',shop::text,true);
            RETURN QUERY SELECT jsonb_build_object(
                'store_id',shop,'store_name',b.name,'host',h.host,'number',n.number,'order_id',o.id,
                'case_id',c.id,'case_state',CASE WHEN c.id IS NULL THEN NULL
                         WHEN c.resolved_at IS NULL THEN 'open' ELSE 'resolved' END,
                'topic',c.topic,'security',coalesce(h.suspension_reason='security',false),
                'accessible',NOT staff OR w.expires_at IS NOT NULL,'access_until',w.expires_at)
              FROM public.direct_orders o JOIN public.store_hosts h USING(store_id)
              JOIN public.stores b USING(store_id)
              JOIN public.support_numbers n ON n.store_id=o.store_id AND n.order_id=o.id
              LEFT JOIN LATERAL (
                  SELECT * FROM public.support_cases x WHERE x.store_id=shop AND x.order_id=o.id
                  ORDER BY x.created_at DESC,x.id LIMIT 1
              ) c ON true
              LEFT JOIN public.support_access w ON w.store_id=shop AND w.order_id=o.id
                AND w.case_id=c.id AND w.sid=session_key AND w.expires_at>clock_timestamp()
              WHERE o.store_id=shop AND (requested IS NULL OR o.id=requested)
                 AND ((NOT staff AND o.actor=s.actor) OR (staff AND c.agent=s.actor))
              ORDER BY o.created_at DESC,o.id;
          END LOOP;
        END $$
    """)
    op.execute("""
        CREATE FUNCTION support_target(session_key text,shop uuid,ord uuid) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE item jsonb;
        BEGIN
          IF shop IS NULL OR ord IS NULL THEN RETURN NULL; END IF;
          SELECT x INTO item FROM public.support_directory(session_key,shop,ord) x;
          IF item IS NULL THEN RETURN NULL; END IF;
          PERFORM FROM public.store_hosts WHERE store_id=shop FOR SHARE;
          PERFORM FROM public.direct_orders WHERE store_id=shop AND id=ord FOR NO KEY UPDATE;
          PERFORM FROM public.payment_orders WHERE store_id=shop AND order_id=ord FOR NO KEY UPDATE;
          IF NOT FOUND THEN RETURN NULL; END IF;
          SELECT x INTO item FROM public.support_directory(session_key,shop,ord) x;
          RETURN item||jsonb_build_object('delivered',public.fulfillment_delivered(shop,ord));
        END $$
    """)
    op.execute("""
        CREATE FUNCTION support_replay(session_key text,shop uuid,ord uuid,op uuid,body jsonb)
        RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE prior public.support_events%ROWTYPE; item jsonb;
        BEGIN
            item:=public.support_target(session_key,shop,ord);
            IF item IS NULL OR ((item->>'accessible')::boolean IS NOT TRUE
               AND body->>'action'<>'access')
              THEN RAISE insufficient_privilege; END IF;
            SELECT e.* INTO prior FROM public.support_events e
               JOIN public.support_sessions s USING(actor)
              WHERE e.store_id=shop AND s.sid=session_key AND e.operation=op;
            IF NOT FOUND THEN RETURN false; END IF;
            IF prior.order_id<>ord OR prior.details IS DISTINCT FROM body
                THEN RAISE check_violation; END IF;
            RETURN true;
        END $$
    """)


def journal() -> None:
    op.execute("""
        CREATE FUNCTION support_record(session_key text,shop uuid,ord uuid,op uuid,body jsonb)
        RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            s public.support_sessions%ROWTYPE; item jsonb; current_case uuid;
            verb text:=body->>'action';
        BEGIN
            item:=public.support_target(session_key,shop,ord);
            IF item IS NULL OR op IS NULL OR verb IS NULL OR body ? 'password'
                THEN RAISE insufficient_privilege; END IF;
            SELECT * INTO s FROM public.support_sessions WHERE sid=session_key;
            current_case:=(item->>'case_id')::uuid;
            IF s.store_id IS NOT NULL THEN
                IF verb='open' AND item->>'case_state' IS DISTINCT FROM 'open' THEN
                  current_case:=op;
                  INSERT INTO public.support_cases(store_id,order_id,id,agent,topic)
                     SELECT shop,ord,op,agent,body->>'topic' FROM public.support_roster
                       WHERE store_id=shop AND active;
                  IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
                ELSIF verb='rate' AND (item->>'delivered')::boolean THEN
                  INSERT INTO public.support_ratings VALUES(shop,ord,(body->>'stars')::smallint);
                ELSE RAISE check_violation;
                END IF;
            ELSE
                IF current_case IS NULL OR (body->>'case_id')::uuid IS DISTINCT FROM current_case
                   THEN RAISE insufficient_privilege; END IF;
                IF verb='access' THEN
                    IF char_length(btrim(coalesce(body->>'note','')))<8 OR
                       ((item->>'security')::boolean AND (body->>'verified')::boolean IS NOT TRUE)
                    THEN RAISE insufficient_privilege; END IF;
                    INSERT INTO public.support_access VALUES(shop,ord,current_case,session_key,
                        least(clock_timestamp()+interval '5 minutes',s.expires_at))
                    ON CONFLICT(store_id,order_id,case_id,sid)
                       DO UPDATE SET expires_at=excluded.expires_at;
                ELSIF (item->>'accessible')::boolean IS NOT TRUE OR item->>'case_state'<>'open'
                    THEN RAISE insufficient_privilege;
                ELSIF verb='resolve' THEN
                    UPDATE public.support_cases SET resolved_at=clock_timestamp()
                        WHERE store_id=shop AND order_id=ord AND id=current_case
                           AND resolved_at IS NULL;
                    IF NOT FOUND THEN RAISE check_violation; END IF;
                ELSIF verb NOT IN ('adjust','refund','fail_refund',
                  'refund_timeout','retry','reconcile')
                    THEN RAISE insufficient_privilege;
                END IF;
            END IF;
            INSERT INTO public.support_events
              (store_id,order_id,actor,operation,case_id,action,details)
                VALUES(shop,ord,s.actor,op,current_case,verb,body);
        END $$
    """)
    details()


def details() -> None:
    op.execute("""
        CREATE FUNCTION support_detail(session_key text,shop uuid,ord uuid)
        RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE item jsonb; lines jsonb; history jsonb; charge text; person uuid; staff boolean;
        BEGIN
          item:=public.support_target(session_key,shop,ord);
          IF (item->>'accessible')::boolean IS NOT TRUE THEN RAISE insufficient_privilege; END IF;
          SELECT actor,store_id IS NULL INTO person,staff
             FROM public.support_sessions WHERE sid=session_key;
          PERFORM set_config('app.support_session',session_key,true);
          INSERT INTO public.support_events
            (store_id,order_id,actor,operation,case_id,action,details)
            VALUES(shop,ord,person,gen_random_uuid(),(item->>'case_id')::uuid,'read','{}');
          SELECT jsonb_agg(jsonb_build_object(
            'id',entry->>'id',
              'title',concat_ws(' · ',entry->>'name',
              CASE entry->>'color' WHEN 'blue' THEN 'Azul' WHEN 'white' THEN 'Branca'
                WHEN 'green' THEN 'Verde' ELSE entry->>'color' END,entry->>'size'),
            'quantity',(entry->>'quantity')::int,'net_cents',(entry->>'net_cents')::bigint,
            'cancelled',coalesce((SELECT sum(c.quantity) FROM public.direct_cancellations c
                WHERE c.store_id=shop AND c.order_id=ord AND c.line_id=(entry->>'id')::uuid),0),
            'shipped',public.fulfillment_shipped(shop,ord,(entry->>'id')::uuid)
          ) ORDER BY pos) INTO lines FROM public.direct_orders o,
             jsonb_array_elements(o.details->'lines') WITH ORDINALITY AS part(entry,pos)
             WHERE o.store_id=shop AND o.id=ord;
          SELECT jsonb_agg(jsonb_build_object('at',e.at,'action',e.action,'reference',e.operation,
            'note',CASE WHEN e.action<>'access' OR staff THEN e.details->>'note' END)
            ORDER BY e.sequence_no) INTO history FROM public.support_events e
            WHERE e.store_id=shop AND e.order_id=ord AND e.action<>'read';
          SELECT q.state INTO charge FROM public.payment_outbox q
            JOIN public.payment_attempts t ON t.store_id=q.store_id AND t.order_id=q.order_id
               AND t.id=q.attempt_id
            WHERE q.store_id=shop AND q.order_id=ord AND t.adjustment_id IS NULL
            ORDER BY t.sequence_no DESC LIMIT 1;
          RETURN jsonb_build_object('item',item,'lines',lines,'history',coalesce(history,'[]'),
            'delivered',item->'delivered','charge_state',charge,'stars',
              (SELECT stars FROM public.support_ratings
                WHERE store_id=shop AND order_id=ord));
        END $$
    """)
    op.execute("""
        CREATE FUNCTION support_permit(shop uuid,ord uuid,writing boolean) RETURNS boolean
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
          SELECT EXISTS(
              SELECT FROM public.support_events e JOIN public.support_sessions s ON e.actor=s.actor
                JOIN public.support_roster r ON r.store_id=e.store_id
                JOIN public.direct_orders o ON o.store_id=shop AND o.id=ord
              WHERE e.store_id=shop AND e.order_id=ord AND e.action='read' AND r.active
                AND e.transaction_id=pg_current_xact_id_if_assigned()
                AND s.sid=current_setting('app.support_session',true)
                   AND s.expires_at>clock_timestamp()
                AND ((NOT writing AND s.store_id=shop AND o.actor=s.actor)
                  OR (s.store_id IS NULL AND r.agent=s.actor AND EXISTS(
                    SELECT FROM public.support_access a JOIN public.support_cases c
                      ON c.store_id=a.store_id AND c.order_id=a.order_id AND c.id=a.case_id
                    WHERE a.store_id=shop AND a.order_id=ord AND a.sid=s.sid AND a.case_id=e.case_id
                      AND c.agent=s.actor AND (NOT writing OR c.resolved_at IS NULL)
                      AND a.expires_at>clock_timestamp()
                  )))
          )
        $$
    """)
    op.execute("""
        CREATE FUNCTION support_cancel(session_key text,shop uuid,ord uuid,
          part uuid,units integer,op uuid)
        RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE purchased integer;cancelled integer;
        BEGIN
          IF session_key IS DISTINCT FROM current_setting('app.support_session',true)
            OR NOT public.support_permit(shop,ord,true) THEN RAISE insufficient_privilege; END IF;
          SELECT (item->>'quantity')::integer INTO purchased FROM public.direct_orders o,
            jsonb_array_elements(o.details->'lines') item
            WHERE o.store_id=shop AND o.id=ord AND (item->>'id')::uuid=part;
          SELECT coalesce(sum(quantity),0) INTO cancelled FROM public.direct_cancellations
            WHERE store_id=shop AND order_id=ord AND line_id=part;
          IF purchased IS NULL OR units<>1 OR cancelled+units>purchased
             THEN RAISE check_violation; END IF;
          INSERT INTO public.direct_cancellations VALUES(shop,ord,part,units,op);
        END $$
    """)


def incident() -> None:
    op.execute("""
        CREATE FUNCTION support_incident(session_key text,op uuid,body jsonb) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            person uuid; shop uuid; ord uuid; prior public.support_events%ROWTYPE;
            item jsonb; grant_body jsonb;
        BEGIN
            IF (public.support_user(session_key)->>'role') IS DISTINCT FROM 'agent'
               OR (body->'verified') IS DISTINCT FROM 'true'::jsonb
               OR char_length(btrim(coalesce(body->>'note','')))<8
               OR op IS NULL OR body ? 'password'
               THEN RAISE insufficient_privilege; END IF;
            SELECT actor INTO person FROM public.support_sessions WHERE sid=session_key;
            SELECT h.store_id INTO shop FROM public.store_hosts h
              JOIN public.support_roster r USING(store_id)
              WHERE h.host=body->>'host' AND NOT h.active AND h.suspension_reason='security'
                AND r.agent=person AND r.active FOR SHARE OF h,r;
            IF NOT FOUND THEN RETURN NULL; END IF;
            PERFORM set_config('app.store_id',shop::text,true);
            SELECT o.id INTO ord FROM public.direct_orders o
              JOIN public.support_numbers n ON n.store_id=o.store_id AND n.order_id=o.id
              WHERE o.store_id=shop AND n.number=(body->>'number')::bigint
              FOR NO KEY UPDATE OF o;
            IF NOT FOUND THEN RETURN NULL; END IF;
            grant_body:=body||jsonb_build_object('action','access','case_id',op);
            SELECT * INTO prior FROM public.support_events
               WHERE store_id=shop AND actor=person AND operation=op;
            IF FOUND THEN
                IF prior.order_id<>ord OR prior.details IS DISTINCT FROM grant_body
                    THEN RAISE check_violation; END IF;
                item:=public.support_target(session_key,shop,ord);
                IF (item->>'accessible')::boolean IS NOT TRUE
                   OR (item->>'case_id')::uuid IS DISTINCT FROM op
                    THEN RAISE insufficient_privilege; END IF;
                RETURN item;
            END IF;
            INSERT INTO public.support_cases(store_id,order_id,id,agent,topic)
              VALUES(shop,ord,op,person,body->>'topic');
            INSERT INTO public.support_events
              (store_id,order_id,actor,operation,case_id,action,details)
              VALUES(shop,ord,person,gen_random_uuid(),op,'open',
                      jsonb_build_object('topic',body->>'topic'));
            PERFORM public.support_record(session_key,shop,ord,op,grant_body);
            RETURN public.support_target(session_key,shop,ord);
        END $$
    """)
