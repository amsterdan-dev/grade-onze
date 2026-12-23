"""Independent rehearsal journal for seller payouts. Never credit on a read."""

from alembic import op

revision = "0032_settlements"
down_revision = "0031_fulfillment"


def upgrade() -> None:
    tables()
    position()
    statements()
    decisions()
    for signature in (
        "settlement_actor(uuid)",
        "settlement_item(uuid,uuid)",
        "settlement_view(uuid,date)",
        "settlement_event(uuid,uuid,uuid,text,bigint,text)",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC")


def tables() -> None:
    op.execute("""
        CREATE TABLE settlement_operators(
            store_id uuid,actor uuid,active boolean NOT NULL DEFAULT true,
            PRIMARY KEY(store_id,actor),
            FOREIGN KEY(store_id,actor) REFERENCES members(store_id,actor)
        )
    """)
    op.execute("""
        CREATE TABLE settlement_events(
            store_id uuid,order_id uuid,sequence_no bigint GENERATED ALWAYS AS IDENTITY,
            actor uuid NOT NULL,operation uuid NOT NULL,
            action text NOT NULL CHECK(action IN ('confirm','reverse','dispute','release_dispute')),
            amount_cents bigint NOT NULL CHECK(amount_cents BETWEEN 1 AND 9007199254740991),
            revision text NOT NULL CHECK(revision ~ '^[0-9a-f]{64}$'),
            recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY(store_id,order_id,sequence_no),
            UNIQUE(store_id,actor,operation),
            UNIQUE(store_id,order_id,revision),
            FOREIGN KEY(store_id,actor) REFERENCES settlement_operators,
            FOREIGN KEY(store_id,order_id) REFERENCES payment_orders
        )
    """)
    op.execute(
        "CREATE INDEX payment_notice_origin ON payment_events(store_id,order_id,movement_id)"
    )
    scope = "store_id=nullif(current_setting('app.store_id',true),'')::uuid"
    for table in ("settlement_operators", "settlement_events"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY read_own ON {table} FOR SELECT TO grade_schema USING ({scope})
        """)
        op.execute(f"""
            CREATE POLICY insert_own ON {table} FOR INSERT TO grade_schema WITH CHECK ({scope})
        """)
    op.execute(f"""
        CREATE POLICY revoke_operator ON settlement_operators FOR UPDATE TO grade_schema
        USING ({scope}) WITH CHECK ({scope})
    """)
    op.execute("""
        CREATE FUNCTION settlement_actor(shop uuid) RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid;
        BEGIN
            person:=public.require_campaign_actor(shop);
            PERFORM FROM public.settlement_operators s WHERE s.store_id=shop
                AND s.actor=person AND s.active FOR SHARE;
            IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
            RETURN person;
        END $$
    """)


def position() -> None:
    # Keep the on-book and provider references separate. A refund timeout can
    # appear on one side before the adjustment is reconciled on the other.
    op.execute("""
        CREATE FUNCTION settlement_item(shop uuid,ord uuid) RETURNS jsonb
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp
        SET timezone='UTC' AS $$
            WITH book AS (
                SELECT m.movement_id AS ref,m.recorded_at AS stamp,m.amount,
                    CASE WHEN a.reason='excess' THEN 'excess_return' ELSE m.action END AS kind,
                    s.actor
                FROM public.payment_movements m
                JOIN public.payment_attempts t ON t.store_id=shop AND t.order_id=ord
                    AND t.id=m.attempt_id
                LEFT JOIN public.payment_adjustments a ON a.store_id=shop AND a.order_id=ord
                    AND a.id=t.adjustment_id
                LEFT JOIN public.settlement_events s ON s.store_id=shop AND s.order_id=ord
                    AND s.action=m.action AND m.action IN ('dispute','release_dispute')
                WHERE m.store_id=shop AND m.order_id=ord
            ), provider AS (
                SELECT DISTINCT e.movement_id AS ref,e.amount,
                    CASE WHEN a.reason='excess' THEN 'excess_return'
                         WHEN a.id IS NOT NULL THEN 'refund' ELSE e.action END AS kind
                FROM public.payment_events e
                JOIN public.payment_attempts t ON t.store_id=shop AND t.order_id=ord
                    AND t.id=e.attempt_id
                LEFT JOIN public.payment_adjustments a ON a.store_id=shop AND a.order_id=ord
                    AND a.id=t.adjustment_id
                WHERE e.store_id=shop AND e.order_id=ord AND (
                    e.action IN ('capture','excess','refund','dispute','release_dispute')
                    OR (e.action IN ('refund_timeout','reconcile') AND a.id IS NOT NULL))
            ), transfers AS (
                SELECT operation AS ref,recorded_at AS stamp,amount_cents AS amount,
                    action AS kind,actor FROM public.settlement_events
                WHERE store_id=shop AND order_id=ord AND action IN ('confirm','reverse')
            ), summary AS (
                SELECT jsonb_build_object(
                    'total',p.total_cents,
                    'captured',sum(amount) FILTER (WHERE kind IN ('capture','excess')),
                    'refunded',coalesce(sum(amount) FILTER (
                        WHERE kind IN ('refund','excess_return')),0),
                    'excess_refunded',coalesce(sum(amount) FILTER (WHERE kind='excess_return'),0),
                    'disputed',sum(CASE kind WHEN 'dispute' THEN amount
                        WHEN 'release_dispute' THEN -amount ELSE 0 END),
                    'pending',coalesce((SELECT sum(a.amount) FROM public.payment_adjustments a
                        WHERE a.store_id=shop AND a.order_id=ord AND NOT EXISTS(
                            SELECT FROM public.payment_attempts t WHERE t.store_id=shop
                                AND t.order_id=ord AND t.adjustment_id=a.id
                                AND t.state='refunded')),0)
                ) AS balance,p.suspension IS NOT NULL AS blocked
                FROM public.payment_orders p CROSS JOIN book
                WHERE p.store_id=shop AND p.order_id=ord
                GROUP BY p.total_cents,p.suspension HAVING bool_or(kind='capture')
            ), snapshot AS (
                SELECT jsonb_build_object(
                    'order',ord,'source',CASE WHEN EXISTS(SELECT FROM public.team_orders
                        WHERE store_id=shop AND order_id=ord) THEN 'team' ELSE 'direct' END,
                    'blocked',blocked,'balance',balance,
                    -- The original total less allocated line values preserves the
                    -- checkout freight even if today's rate or coupon has changed.
                    'cancelled_shipping',(
                        SELECT CASE WHEN d.details->>'delivery'='shipping'
                            THEN (d.details->>'total_cents')::bigint
                                 - sum((part->>'net_cents')::bigint)
                            ELSE 0 END
                        FROM public.direct_orders d
                        CROSS JOIN LATERAL jsonb_array_elements(d.details->'lines') part
                        LEFT JOIN public.stock_allocations a ON a.store_id=d.store_id
                             AND a.order_id=d.id AND a.line_id=(part->>'id')::uuid
                        WHERE d.store_id=shop AND d.id=ord
                        GROUP BY d.store_id,d.id
                        HAVING bool_and(coalesce(a.cancelled=(part->>'quantity')::int,false))
                    ),
                    'delivered',coalesce(public.fulfillment_delivered(shop,ord),false),
                    'mismatch',EXISTS(SELECT FROM provider FULL JOIN book USING(ref,amount,kind)
                                      WHERE book.ref IS NULL OR provider.ref IS NULL),
                    'transferred',coalesce((SELECT sum(CASE WHEN kind='confirm' THEN amount
                        ELSE -amount END) FROM transfers),0),
                    'movements',(SELECT jsonb_agg(jsonb_build_object(
                        'reference',ref,'at',stamp,'kind',kind,'cents',amount,'actor',actor)
                        ORDER BY stamp,ref) FROM (
                            SELECT * FROM book UNION ALL SELECT * FROM transfers
                        ) rows)
                ) AS facts FROM summary
            )
            SELECT facts||jsonb_build_object(
                'revision',encode(sha256(convert_to(facts::text,'UTF8')),'hex')
            ) FROM snapshot
        $$
    """)


def statements() -> None:
    op.execute("""
        CREATE FUNCTION settlement_view(shop uuid,cutoff date) RETURNS SETOF jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid; publisher boolean;
        BEGIN
            person:=public.settlement_actor(shop);
            publisher:=public.campaign_editor(shop,person);
            IF cutoff IS NULL OR NOT isfinite(cutoff) THEN RAISE check_violation; END IF;
            -- Don't lose a carry-over position on a day without a payment notice.
            RETURN QUERY
                WITH accounts AS MATERIALIZED (
                    SELECT p.order_id,public.settlement_item(shop,p.order_id) item
                    FROM public.payment_orders p
                    WHERE p.store_id=shop AND (
                        EXISTS(SELECT FROM public.direct_orders d WHERE d.store_id=shop
                            AND d.id=p.order_id) OR EXISTS(SELECT FROM public.team_orders t
                            WHERE t.store_id=shop AND t.order_id=p.order_id))
                )
                SELECT item||jsonb_build_object('publisher',publisher)
                FROM accounts WHERE item IS NOT NULL
                ORDER BY item->'movements'->-1->>'at' DESC,order_id;
        END $$
    """)


def decisions() -> None:
    op.execute("""
        CREATE FUNCTION settlement_event(shop uuid,ord uuid,command uuid,verb text,
            cents bigint,expected text) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            person uuid;
            prior public.settlement_events%ROWTYPE;
            item jsonb;
            balance jsonb;
            disputed bigint;
            gross bigint;
            excess bigint;
            seller bigint;
            sent bigint;
            permitted bigint;
        BEGIN
            person:=public.settlement_actor(shop);
            IF verb IN ('dispute','release_dispute') THEN
                PERFORM public.require_catalog_publisher(shop,person);
            END IF;
            PERFORM pg_advisory_xact_lock(hashtextextended(
                'settlement/'||shop::text||person::text||command::text,0));
            SELECT * INTO prior FROM public.settlement_events
            WHERE store_id=shop AND actor=person AND operation=command;
            IF FOUND THEN
                IF (prior.order_id,prior.action,prior.amount_cents,prior.revision)
                    IS DISTINCT FROM (ord,verb,cents,expected) THEN RAISE check_violation; END IF;
                RETURN true;
            END IF;
            -- Campaign first for notices that can interrupt a workshop order.
            PERFORM FROM public.campaigns c JOIN public.team_orders t
                ON t.store_id=c.store_id AND t.campaign_id=c.id
                WHERE c.store_id=shop AND t.order_id=ord FOR NO KEY UPDATE OF c;
            IF NOT FOUND AND NOT EXISTS(SELECT FROM public.direct_orders
                    WHERE store_id=shop AND id=ord) THEN RAISE check_violation; END IF;
            PERFORM FROM public.payment_orders WHERE store_id=shop AND order_id=ord
                FOR NO KEY UPDATE;
            item:=public.settlement_item(shop,ord);
            IF item IS NULL OR item->>'revision' IS DISTINCT FROM expected OR
                    cents IS NULL OR cents<=0 THEN RAISE check_violation; END IF;
            balance:=item->'balance';
            disputed:=(balance->>'disputed')::bigint;
            excess:=greatest(0,(balance->>'captured')::bigint-(balance->>'total')::bigint
                -(balance->>'excess_refunded')::bigint);
            gross:=(balance->>'captured')::bigint-(balance->>'refunded')::bigint-excess;
            seller:=gross-(gross*5+50)/100;
            sent:=(item->>'transferred')::bigint;
            IF verb IN ('confirm','reverse') THEN
                IF (item->>'blocked')::boolean OR (item->>'mismatch')::boolean
                    OR (balance->>'pending')::bigint<>0 OR excess<>0
                    THEN RAISE check_violation; END IF;
                IF verb='confirm' AND (item->>'delivered')::boolean AND disputed=0
                        AND item->>'cancelled_shipping' IS NULL THEN
                    permitted:=seller-sent;
                ELSIF verb='reverse' THEN
                    permitted:=sent-CASE WHEN disputed>0 THEN 0 ELSE seller END;
                END IF;
            ELSIF verb='dispute' AND NOT EXISTS (
                SELECT FROM public.payment_movements WHERE store_id=shop AND order_id=ord
                    AND action='dispute'
            ) THEN
                permitted:=gross;
            ELSIF verb='release_dispute' THEN
                permitted:=disputed;
            END IF;
            IF permitted IS DISTINCT FROM cents THEN RAISE check_violation; END IF;
            INSERT INTO public.settlement_events(
                store_id,order_id,actor,operation,action,amount_cents,revision)
            VALUES(shop,ord,person,command,verb,cents,expected);
            RETURN false;
        END $$
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve a trilha de repasses. Use correção ou restauração.")
