"""Payment obligations, local provider rehearsal and immutable movements in BRL."""

from alembic import op

revision = "0021_payments"
down_revision = "0020_carts"


def upgrade() -> None:
    obligations()
    receipts()
    access()
    statement()
    checkout()
    adjustments()
    simulations()
    reconciliation()
    for function in (
        "payment_reconciliation(uuid,date)",
        "payment_fulfillable(uuid,uuid)",
        "payment_access(uuid,uuid,text)",
        "payment_attempt(uuid,uuid,uuid)",
        "payment_open(uuid,uuid,bigint,uuid)",
        "payment_read(uuid,uuid)",
        "payment_adjust(uuid,uuid,uuid,bigint,text,uuid,integer)",
        "payment_retry(uuid,uuid,uuid)",
        "payment_suspend(uuid,uuid,boolean)",
        "payment_charge_event(uuid,uuid,text,uuid,uuid,bigint)",
        "payment_refund_event(uuid,uuid,text,uuid,uuid,bigint)",
        "payment_simulate(uuid,uuid,text,uuid,uuid,uuid,uuid,bigint)",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {function} FROM PUBLIC")
    # Only the development/test provisioner grants the laboratory entry points.


def obligations() -> None:
    op.execute("""
        CREATE TABLE payment_accounts(
            store_id uuid PRIMARY KEY REFERENCES stores,
            account uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(),
            UNIQUE(store_id,account)
        )
    """)
    op.execute("""
        CREATE TABLE payment_orders(
            store_id uuid,
            order_id uuid,
            actor uuid NOT NULL,
            total_cents bigint NOT NULL CHECK(total_cents BETWEEN 1 AND 9007199254740991),
            currency text NOT NULL DEFAULT 'BRL' CHECK(currency='BRL'),
            suspension text CHECK(suspension IN ('commercial','security')),
            PRIMARY KEY(store_id,order_id),
            FOREIGN KEY(store_id,actor) REFERENCES members(store_id,actor),
            FOREIGN KEY(store_id) REFERENCES payment_accounts
        )
    """)
    op.execute("""
        CREATE TABLE payment_adjustments(
            store_id uuid, order_id uuid, id uuid,
            amount bigint NOT NULL CHECK(amount>0),
            reason text NOT NULL,
            line_id uuid,
            quantity integer NOT NULL,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY(store_id,order_id,id),
            FOREIGN KEY(store_id,order_id) REFERENCES payment_orders,
            CHECK((reason='cancel' AND line_id IS NOT NULL AND quantity>0)
                OR (reason IN ('discount','excess','undeliverable')
                    AND line_id IS NULL AND quantity=0))
        )
    """)
    op.execute("""
        CREATE TABLE payment_attempts(
            store_id uuid, order_id uuid, id uuid DEFAULT gen_random_uuid(),
            adjustment_id uuid,
            sequence_no bigint GENERATED ALWAYS AS IDENTITY,
            state text NOT NULL DEFAULT 'queued',
            charge_sent_at timestamptz,
            PRIMARY KEY(store_id,order_id,id),
            UNIQUE(store_id,id),
            FOREIGN KEY(store_id,order_id) REFERENCES payment_orders,
            FOREIGN KEY(store_id,order_id,adjustment_id) REFERENCES payment_adjustments,
            CHECK((adjustment_id IS NOT NULL AND charge_sent_at IS NULL
                    AND state IN ('queued','uncertain','failed','refunded'))
               OR (adjustment_id IS NULL AND charge_sent_at IS NULL
                    AND state IN ('queued','expired','failed'))
               OR (adjustment_id IS NULL AND charge_sent_at IS NOT NULL
                    AND state IN ('pending','uncertain','paid','expired','failed')))
        )
    """)
    # NULL is a charge. A confirmed payment or refund keeps the slot closed.
    op.execute("""
        CREATE UNIQUE INDEX payment_outstanding ON payment_attempts
        (store_id,order_id,adjustment_id) NULLS NOT DISTINCT WHERE state<>'failed'
    """)
    op.execute("""
        CREATE TABLE payment_outbox(
            store_id uuid, order_id uuid, attempt_id uuid,
            state text NOT NULL DEFAULT 'queued'
                CHECK(state IN ('queued','delivered','uncertain','held','expiring','closed')),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY(store_id,order_id,attempt_id),
            FOREIGN KEY(store_id,order_id,attempt_id) REFERENCES payment_attempts
        )
    """)


def receipts() -> None:
    op.execute("""
        CREATE TABLE payment_events(
            store_id uuid NOT NULL, order_id uuid NOT NULL, attempt_id uuid NOT NULL,
            environment text DEFAULT 'sandbox' CHECK(environment='sandbox'),
            provider text DEFAULT 'grade' CHECK(provider='grade'),
            account uuid,
            event_id uuid,
            movement_id uuid NOT NULL,
            action text NOT NULL,
            amount bigint NOT NULL CHECK(amount>0),
            received_at timestamptz NOT NULL DEFAULT statement_timestamp(),
            PRIMARY KEY(environment,provider,account,event_id),
            FOREIGN KEY(store_id,account) REFERENCES payment_accounts(store_id,account),
            FOREIGN KEY(store_id,order_id,attempt_id) REFERENCES payment_attempts
        )
    """)
    op.execute("""
        CREATE TABLE payment_movements(
            store_id uuid, order_id uuid NOT NULL, attempt_id uuid NOT NULL,
            movement_id uuid,
            action text NOT NULL CHECK(action IN (
                'capture','excess','refund','dispute','release_dispute'
            )),
            amount bigint NOT NULL CHECK(amount>0),
            recorded_at timestamptz NOT NULL DEFAULT statement_timestamp(),
            PRIMARY KEY(store_id,movement_id),
            UNIQUE(store_id,order_id,attempt_id,action),
            FOREIGN KEY(store_id,order_id,attempt_id) REFERENCES payment_attempts
        )
    """)
    for table in (
        "payment_accounts",
        "payment_orders",
        "payment_attempts",
        "payment_adjustments",
        "payment_outbox",
        "payment_events",
        "payment_movements",
    ):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        tenant = "store_id=nullif(current_setting('app.store_id',true),'')::uuid"
        op.execute(f"""
            CREATE POLICY read_rows ON {table} FOR SELECT TO grade_schema USING ({tenant})
        """)
        op.execute(f"""
            CREATE POLICY add_rows ON {table} FOR INSERT TO grade_schema WITH CHECK ({tenant})
        """)
        if table in {"payment_orders", "payment_attempts", "payment_outbox"}:
            op.execute(f"""
                CREATE POLICY amend_rows ON {table} FOR UPDATE TO grade_schema
                USING ({tenant}) WITH CHECK ({tenant})
            """)


def access() -> None:
    op.execute("""
        CREATE FUNCTION payment_access(shop uuid,person uuid,purpose text) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            caller text:=coalesce(nullif(current_setting('role',true),'none'),session_user);
        BEGIN
            IF shop IS DISTINCT FROM nullif(current_setting('app.store_id',true),'')::uuid
                OR shop IS NULL OR person IS NULL THEN RETURN false; END IF;
            IF caller='grade_schema' THEN RETURN true; END IF;
            IF caller='grade_worker' THEN RETURN purpose IN ('read','worker','notice'); END IF;
            IF purpose='worker' OR caller<>'grade_app' THEN RETURN false; END IF;
            PERFORM FROM public.sessions s
            JOIN public.members m USING(store_id,actor)
            JOIN public.store_hosts h USING(store_id)
            LEFT JOIN public.demo_buyers b USING(store_id,actor)
            LEFT JOIN public.catalog_publishers p USING(store_id,actor)
            WHERE s.store_id=shop AND s.token=current_setting('app.purchase_session',true)
              AND h.active AND m.active AND right(m.email,5)='.test'
              AND h.host IN ('aurora.localhost','mare.localhost')
              AND s.started>clock_timestamp()-interval '8 hours'
              AND s.last_seen>clock_timestamp()-interval '30 minutes'
              AND ((purpose IN ('read','buyer') AND b.active AND s.actor=person)
                  OR (purpose IN ('read','publisher') AND p.active AND m.can_edit))
            FOR SHARE OF h,s;
            RETURN FOUND;
        END $$
    """)


def statement() -> None:
    op.execute("""
        CREATE FUNCTION payment_read(shop uuid,ord uuid) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            person uuid;
            result jsonb;
        BEGIN
            SELECT actor INTO person FROM public.payment_orders
            WHERE store_id=shop AND order_id=ord;
            IF NOT public.payment_access(shop,person,'read') THEN RETURN NULL; END IF;
            -- One snapshot covers the adjustments and the immutable movements.
            WITH claims AS (
                SELECT a.id,a.reason,a.line_id,a.quantity,a.amount,a.created_at,
                       latest.id AS attempt,latest.state
                FROM public.payment_adjustments a JOIN LATERAL (
                    SELECT t.id,t.state FROM public.payment_attempts t
                    WHERE t.store_id=shop AND t.order_id=ord AND t.adjustment_id=a.id
                    ORDER BY t.sequence_no DESC LIMIT 1
                ) latest ON true
                WHERE a.store_id=shop AND a.order_id=ord
            ), transfers AS (
                SELECT coalesce(sum(amount) FILTER (
                          WHERE action IN ('capture','excess')),0) AS captured,
                       coalesce(sum(amount) FILTER (WHERE action='refund'),0) AS refunded,
                       coalesce(sum(CASE action WHEN 'dispute' THEN amount
                           WHEN 'release_dispute' THEN -amount ELSE 0 END),0) AS disputed
                FROM public.payment_movements WHERE store_id=shop AND order_id=ord
            ), summary AS (
                SELECT coalesce(sum(amount) FILTER (WHERE state<>'refunded'),0) AS pending,
                    coalesce(sum(amount) FILTER (
                        WHERE state='refunded' AND reason='excess'),0) AS excess_refunded,
                    bool_or(reason='undeliverable' OR (reason='excess'
                        AND state<>'refunded')) AS needs_resolution,
                    coalesce(jsonb_agg(jsonb_build_object(
                        'id',id,'reason',reason,'line',line_id,'quantity',quantity,
                        'amount',amount,'attempt',attempt,'status',state
                    ) ORDER BY created_at,id),'[]'::jsonb) AS adjustments
                FROM claims
            )
            SELECT jsonb_build_object(
                'account',a.account,'attempt_id',t.id,'adjustments',s.adjustments,
                'status',CASE
                    WHEN m.disputed>0 OR s.needs_resolution THEN 'resolution'
                    WHEN t.state IN ('expired','paid') THEN t.state
                    WHEN o.suspension IS NOT NULL THEN 'held' ELSE t.state END,
                'balance',jsonb_build_object('total',o.total_cents,'captured',m.captured,
                    'refunded',m.refunded,'pending',s.pending,'disputed',m.disputed,
                    'excess_refunded',s.excess_refunded)
            ) INTO result
            FROM public.payment_orders o JOIN public.payment_accounts a USING(store_id)
            JOIN public.payment_attempts t USING(store_id,order_id)
            CROSS JOIN transfers m CROSS JOIN summary s
            WHERE o.store_id=shop AND o.order_id=ord AND t.adjustment_id IS NULL
                AND t.state<>'failed';
            RETURN result;
        END $$
    """)


def checkout() -> None:
    op.execute("""
        CREATE FUNCTION payment_attempt(shop uuid,ord uuid,claim uuid) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            attempt uuid;
        BEGIN
            INSERT INTO public.payment_attempts(store_id,order_id,adjustment_id)
            VALUES (shop,ord,claim) RETURNING id INTO attempt;
            INSERT INTO public.payment_outbox(store_id,order_id,attempt_id)
            VALUES (shop,ord,attempt);
        END $$
    """)
    op.execute("""
        CREATE FUNCTION payment_open(shop uuid,ord uuid,total bigint,person uuid) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            IF NOT public.payment_access(shop,person,'buyer') THEN RETURN false; END IF;
            INSERT INTO public.payment_accounts(store_id) VALUES (shop)
            ON CONFLICT DO NOTHING;
            INSERT INTO public.payment_orders(store_id,order_id,actor,total_cents)
            VALUES (shop,ord,person,total) ON CONFLICT DO NOTHING;
            IF FOUND THEN
                PERFORM public.payment_attempt(shop,ord,NULL);
                RETURN true;
            END IF;
            -- The unique key also arbitrates between independent HTTP keys.
            PERFORM FROM public.payment_orders WHERE store_id=shop AND order_id=ord
            AND actor=person AND total_cents=total FOR NO KEY UPDATE;
            RETURN FOUND;
        END $$
    """)
    suspension()


def suspension() -> None:
    op.execute("""
        CREATE FUNCTION payment_hold(shop uuid,ord uuid,cause text) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            -- A security hold takes precedence until an explicit incident review.
            UPDATE public.payment_orders SET suspension=CASE WHEN suspension='security'
                THEN 'security' ELSE cause END
            WHERE store_id=shop AND (ord IS NULL OR order_id=ord);
            UPDATE public.payment_outbox b SET state=CASE
                WHEN b.state='expiring' OR (cause='security' AND t.state<>'queued')
                THEN 'expiring' ELSE 'held' END
            FROM public.payment_attempts t
            WHERE b.store_id=shop AND t.store_id=shop AND b.attempt_id=t.id
                AND (ord IS NULL OR b.order_id=ord) AND t.adjustment_id IS NULL
                AND t.state NOT IN ('paid','expired');
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION payment_hold(uuid,uuid,text) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION payment_suspend(shop uuid,ord uuid,security boolean) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            person uuid;
        BEGIN
            SELECT actor INTO person FROM public.payment_orders
            WHERE store_id=shop AND order_id=ord;
            IF NOT public.payment_access(shop,person,'worker') THEN RETURN false; END IF;
            PERFORM public.payment_hold(shop,ord,CASE WHEN security THEN 'security'
                ELSE 'commercial' END);
            RETURN true;
        END $$
    """)
    op.execute("""
        CREATE FUNCTION payment_host_suspended() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE prior text:=coalesce(current_setting('app.store_id',true),'');
        BEGIN
            PERFORM set_config('app.store_id',NEW.store_id::text,true);
            PERFORM public.payment_hold(NEW.store_id,NULL,NEW.suspension_reason);
            PERFORM set_config('app.store_id',prior,true);
            RETURN NULL;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION payment_host_suspended() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER payment_host_suspended AFTER UPDATE ON store_hosts
        FOR EACH ROW WHEN (NOT NEW.active AND NEW.suspension_reason IS NOT NULL
            AND (OLD.active OR NEW.suspension_reason IS DISTINCT FROM OLD.suspension_reason))
        EXECUTE FUNCTION payment_host_suspended()
    """)


def adjustments() -> None:
    op.execute("""
        CREATE FUNCTION payment_adjust(shop uuid,ord uuid,claim uuid,value_cents bigint,
            reason_code text,line uuid,qty integer) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            person uuid;
            prior public.payment_adjustments%ROWTYPE;
            totals jsonb;
        BEGIN
            SELECT actor INTO person FROM public.payment_orders
            WHERE store_id=shop AND order_id=ord;
            IF NOT public.payment_access(shop,person,'publisher') THEN RETURN false; END IF;
            PERFORM FROM public.payment_orders WHERE store_id=shop AND order_id=ord
            FOR NO KEY UPDATE;
            SELECT * INTO prior FROM public.payment_adjustments
            WHERE store_id=shop AND order_id=ord AND id=claim;
            IF FOUND THEN
                RETURN (prior.amount,prior.reason,prior.line_id,prior.quantity)
                    IS NOT DISTINCT FROM (value_cents,reason_code,line,qty);
            END IF;
            IF (reason_code IN ('cancel','discount') AND value_cents>0) IS NOT TRUE
                THEN RETURN false; END IF;
            -- The caller may have observed stale credit. Only the statement after the
            -- order lock can be used to make the final decision.
            totals:=public.payment_read(shop,ord)->'balance';
            IF (value_cents<=least((totals->>'total')::bigint,
                (totals->>'captured')::bigint-(totals->>'refunded')::bigint
                -(totals->>'pending')::bigint-(totals->>'disputed')::bigint)) IS NOT TRUE
                THEN RETURN false; END IF;
            INSERT INTO public.payment_adjustments(
                store_id,order_id,id,amount,reason,line_id,quantity)
            VALUES (shop,ord,claim,value_cents,reason_code,line,qty);
            PERFORM public.payment_attempt(shop,ord,claim);
            RETURN true;
        END $$
    """)
    op.execute("""
        CREATE FUNCTION payment_retry(shop uuid,ord uuid,claim uuid) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            person uuid;
            prior text;
        BEGIN
            SELECT actor INTO person FROM public.payment_orders
            WHERE store_id=shop AND order_id=ord;
            IF NOT public.payment_access(shop,person,'publisher') THEN RETURN false; END IF;
            PERFORM FROM public.payment_orders WHERE store_id=shop AND order_id=ord
            FOR NO KEY UPDATE;
            SELECT state INTO prior FROM public.payment_attempts
            WHERE store_id=shop AND order_id=ord AND adjustment_id=claim
            ORDER BY sequence_no DESC LIMIT 1;
            IF NOT FOUND OR prior='uncertain' THEN RETURN false; END IF;
            IF prior='failed' THEN
                PERFORM public.payment_attempt(shop,ord,claim);
            END IF;
            RETURN true;
        END $$
    """)


def simulations() -> None:
    charge_events()
    refund_events()
    op.execute("""
        CREATE FUNCTION payment_simulate(shop uuid,ord uuid,verb text,event_ref uuid,claim uuid,
            attempt uuid,movement uuid,value_cents bigint) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            account_id uuid;
            person uuid;
            purpose text;
            prior public.payment_events%ROWTYPE;
            result boolean;
        BEGIN
            SELECT actor,account INTO person,account_id FROM public.payment_orders
            JOIN public.payment_accounts USING(store_id)
            WHERE store_id=shop AND order_id=ord;
            purpose:=CASE
                WHEN claim IS NOT NULL OR verb IN ('dispute','release_dispute','excess')
                THEN 'publisher' ELSE 'buyer' END;
            IF NOT public.payment_access(shop,person,purpose)
                AND NOT (verb IN ('expire','capture','reconcile','refund','fail_refund')
                    AND public.payment_access(shop,person,'notice'))
                THEN RETURN false; END IF;
            PERFORM FROM public.payment_orders WHERE store_id=shop AND order_id=ord
            FOR NO KEY UPDATE;
            -- Lock the event namespace *before* looking for a replay. A second
            -- order could otherwise race and consume the same provider event.
            PERFORM pg_advisory_xact_lock(hashtextextended(account_id::text||event_ref::text,0));
            SELECT * INTO prior FROM public.payment_events
            WHERE account=account_id AND event_id=event_ref;
            IF FOUND THEN
                RETURN prior.order_id=ord AND prior.action=verb AND EXISTS (
                    SELECT FROM public.payment_attempts WHERE store_id=shop AND order_id=ord
                    AND id=prior.attempt_id AND adjustment_id IS NOT DISTINCT FROM claim
                );
            END IF;
            PERFORM FROM public.payment_attempts
            WHERE store_id=shop AND order_id=ord AND id=attempt
                AND adjustment_id IS NOT DISTINCT FROM claim;
            IF NOT FOUND OR value_cents<=0 OR movement IS NULL THEN RETURN false; END IF;
            IF claim IS NULL THEN
                result:=public.payment_charge_event(shop,ord,verb,attempt,movement,value_cents);
            ELSE
                result:=public.payment_refund_event(shop,ord,verb,attempt,movement,value_cents);
            END IF;
            IF NOT result THEN RETURN false; END IF;
            INSERT INTO public.payment_events(
                store_id,order_id,attempt_id,account,event_id,movement_id,action,amount)
            VALUES (shop,ord,attempt,account_id,event_ref,movement,verb,value_cents);
            RETURN true;
        END $$
    """)


def charge_events() -> None:
    # The inventory migration decides the outcome after locking its allocations.
    # Other payment sources may have no retail stock to commit.
    op.execute("""
        CREATE FUNCTION payment_fulfillable(shop uuid,ord uuid) RETURNS boolean
        LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            RETURN true;
        END $$
    """)
    op.execute("""
        CREATE FUNCTION payment_charge_event(shop uuid,ord uuid,verb text,attempt uuid,
            movement uuid,value_cents bigint) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            prior text;
            outcome text;
            task text;
            total bigint;
            blocked boolean;
            sent_at timestamptz;
            compensating text;
            claim uuid;
            sums jsonb;
        BEGIN
            SELECT t.state,o.total_cents,o.suspension IS NOT NULL,t.charge_sent_at
            INTO prior,total,blocked,sent_at
            FROM public.payment_orders o JOIN public.payment_attempts t USING(store_id,order_id)
            WHERE t.store_id=shop AND t.order_id=ord AND t.id=attempt;
            IF value_cents<>total AND verb NOT IN ('dispute','release_dispute')
                THEN RETURN false; END IF;
            IF verb IN ('issue','timeout') THEN
                IF blocked OR prior='pending' THEN RETURN true; END IF;
                IF prior='uncertain' THEN RETURN verb='timeout'; END IF;
                IF prior<>'queued' THEN RETURN false; END IF;
                sent_at:=clock_timestamp();
                outcome:=CASE verb WHEN 'issue' THEN 'pending' ELSE 'uncertain' END;
                task:=CASE verb WHEN 'issue' THEN 'delivered' ELSE 'uncertain' END;
            ELSIF verb='reconcile' THEN
                IF prior<>'uncertain' OR blocked THEN RETURN true; END IF;
                outcome:='pending';
                task:='delivered';
            ELSIF verb='expire' THEN
                -- Capture wins over a stale expiration notice for the same charge.
                IF prior IN ('expired','paid') THEN RETURN true; END IF;
                outcome:='expired';
                task:='closed';
            ELSIF verb IN ('capture','excess','dispute','release_dispute') THEN
                -- Expiry also closes unsent tasks, including those held by suspension.
                IF sent_at IS NULL OR (verb<>'capture' AND prior<>'paid') THEN
                    RETURN false;
                END IF;
                IF EXISTS (SELECT FROM public.payment_movements WHERE store_id=shop
                    AND order_id=ord AND attempt_id=attempt AND action=verb) THEN
                    RETURN true;
                END IF;
                IF verb IN ('dispute','release_dispute') THEN
                    sums:=public.payment_read(shop,ord)->'balance';
                    IF verb='release_dispute' THEN
                        IF value_cents<>(sums->>'disputed')::bigint THEN RETURN false; END IF;
                    ELSIF value_cents<>total-(sums->>'refunded')::bigint
                            +(sums->>'excess_refunded')::bigint
                        THEN RETURN false;
                    END IF;
                END IF;
                INSERT INTO public.payment_movements(
                    store_id,order_id,attempt_id,movement_id,action,amount)
                VALUES (shop,ord,attempt,movement,verb,value_cents);
                IF verb='excess' THEN
                    compensating:='excess';
                ELSIF verb='capture' THEN
                    IF prior='expired' OR blocked THEN
                        compensating:='undeliverable';
                    ELSIF NOT public.payment_fulfillable(shop,ord) THEN
                        compensating:='undeliverable';
                    END IF;
                END IF;
                IF compensating IS NOT NULL THEN
                    claim:=gen_random_uuid();
                    INSERT INTO public.payment_adjustments(
                        store_id,order_id,id,amount,reason,quantity)
                    VALUES (shop,ord,claim,value_cents,compensating,0);
                    PERFORM public.payment_attempt(shop,ord,claim);
                END IF;
                outcome:='paid';
                task:='closed';
            ELSE
                RETURN false;
            END IF;
            UPDATE public.payment_attempts SET state=outcome,charge_sent_at=sent_at
            WHERE store_id=shop AND order_id=ord AND id=attempt;
            UPDATE public.payment_outbox SET state=task
            WHERE store_id=shop AND order_id=ord AND attempt_id=attempt;
            RETURN true;
        END $$
    """)


def refund_events() -> None:
    op.execute("""
        CREATE FUNCTION payment_refund_event(shop uuid,ord uuid,verb text,attempt uuid,
            movement uuid,value_cents bigint) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            prior text;
            outcome text;
        BEGIN
            SELECT t.state INTO prior FROM public.payment_adjustments a
            JOIN public.payment_attempts t USING(store_id,order_id)
            WHERE t.store_id=shop AND t.order_id=ord AND t.id=attempt
                AND t.adjustment_id=a.id AND a.amount=value_cents;
            IF NOT FOUND THEN RETURN false; END IF;
            IF prior='refunded' THEN RETURN verb IN ('refund','reconcile'); END IF;
            IF prior='failed' THEN RETURN verb='fail_refund'; END IF;
            IF verb='refund_timeout' THEN
                outcome:='uncertain';
            ELSIF verb='fail_refund' AND prior='queued' THEN
                outcome:='failed';
            ELSIF verb='refund' OR (verb='reconcile' AND prior='uncertain') THEN
                INSERT INTO public.payment_movements(
                    store_id,order_id,attempt_id,movement_id,action,amount)
                VALUES (shop,ord,attempt,movement,'refund',value_cents);
                outcome:='refunded';
            ELSE
                RETURN false;
            END IF;
            UPDATE public.payment_attempts SET state=outcome
            WHERE store_id=shop AND order_id=ord AND id=attempt;
            UPDATE public.payment_outbox SET state=CASE
                WHEN outcome='uncertain' THEN 'uncertain' ELSE 'closed' END
            WHERE store_id=shop AND order_id=ord AND attempt_id=attempt;
            RETURN true;
        END $$
    """)


def reconciliation() -> None:
    op.execute("""
        CREATE INDEX payment_movement_day ON payment_movements(store_id,recorded_at,order_id)
    """)
    op.execute("""
        CREATE INDEX payment_event_day ON payment_events(store_id,received_at,order_id)
    """)
    op.execute("""
        CREATE FUNCTION payment_reconciliation(shop uuid,cutoff date)
        RETURNS TABLE(source text,receipt uuid,reference uuid,day_utc date,kind text,cents bigint)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            -- A refund can change commission on an order from an earlier day.
            -- Load the opening entries only for orders touched in this interval.
            WITH bounds AS (
                SELECT cutoff::timestamp AT TIME ZONE 'UTC' AS starts,
                    (cutoff+1)::timestamp AT TIME ZONE 'UTC' AS ends
            ), touched AS (
                SELECT m.order_id FROM public.payment_movements m CROSS JOIN bounds
                    WHERE m.store_id=shop AND m.recorded_at>=starts AND m.recorded_at<ends
                UNION
                SELECT e.order_id FROM public.payment_events e CROSS JOIN bounds
                    WHERE e.store_id=shop AND e.received_at>=starts AND e.received_at<ends
            ), records AS (
                SELECT 'ledger' AS origin,m.order_id,m.attempt_id,m.movement_id,m.recorded_at AS at,
                    m.action,m.amount
                FROM public.payment_movements m JOIN touched USING(order_id) CROSS JOIN bounds
                WHERE m.store_id=shop AND m.recorded_at<ends
                UNION ALL
                SELECT 'provider',e.order_id,e.attempt_id,e.movement_id,e.received_at,
                    e.action,e.amount
                FROM public.payment_events e JOIN touched USING(order_id) CROSS JOIN bounds
                WHERE e.store_id=shop AND e.received_at<ends
                    AND e.action IN ('capture','excess','refund','dispute','release_dispute',
                        'refund_timeout','reconcile')
            )
            SELECT DISTINCT ON (r.origin,r.movement_id)
              r.origin,r.order_id,r.movement_id,(r.at AT TIME ZONE 'UTC')::date,
              CASE WHEN r.action='release_dispute' THEN 'release'
                   WHEN a.reason='excess' THEN 'excess_return'
                   WHEN a.id IS NOT NULL THEN 'refund' ELSE r.action END,
              r.amount
            FROM records r JOIN public.payment_attempts t
                ON t.store_id=shop AND t.order_id=r.order_id AND t.id=r.attempt_id
            LEFT JOIN public.payment_adjustments a
                ON a.store_id=shop AND a.order_id=r.order_id AND a.id=t.adjustment_id
            WHERE r.action<>'reconcile' OR a.id IS NOT NULL
            ORDER BY r.origin,r.movement_id,r.at
        $$
    """)
