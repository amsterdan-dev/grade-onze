"""One campaign purchase per membership, with immutable unit prices and cancellations."""

from alembic import op

revision = "0026_team_sales"
down_revision = "0025_roster"


def upgrade() -> None:
    sales()
    open_sale()
    intake()
    guards()
    facts()
    expire_due()
    cancellation()
    for signature in (
        "team_open(uuid,uuid,uuid,bigint,jsonb)",
        "team_sales_for(uuid,uuid)",
        "team_expire_due(uuid,uuid)",
        "team_void(uuid,uuid,uuid,uuid,uuid,boolean)",
        "campaign_has_sale(uuid,uuid,uuid)",
        "campaign_owes_pieces(uuid,uuid,uuid)",
        "campaign_charge_expired(uuid,uuid,uuid)",
        "payment_fulfillable(uuid,uuid)",
        "stock_fulfillable(uuid,uuid)",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC")


def sales() -> None:
    op.execute("""
        CREATE TABLE team_orders(
            store_id uuid, order_id uuid DEFAULT gen_random_uuid(),
            campaign_id uuid NOT NULL, member_id uuid NOT NULL,
            revision bigint NOT NULL CHECK(revision>0),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            paid_at timestamptz,
            PRIMARY KEY(store_id,order_id),
            UNIQUE(store_id,campaign_id,member_id),
            FOREIGN KEY(store_id,campaign_id,member_id)
                REFERENCES campaign_members(store_id,campaign_id,id),
            FOREIGN KEY(store_id,order_id) REFERENCES payment_orders(store_id,order_id)
                DEFERRABLE INITIALLY DEFERRED
        )
    """)
    op.execute("""
        CREATE TABLE team_lines(
            store_id uuid, order_id uuid, id uuid DEFAULT gen_random_uuid(),
            grid_id uuid NOT NULL DEFAULT gen_random_uuid(),
            group_name text NOT NULL CHECK(group_name IN ('blue','white','kit')),
            unit_cents bigint NOT NULL CHECK(unit_cents>0),
            PRIMARY KEY(store_id,order_id,id),
            FOREIGN KEY(store_id,order_id) REFERENCES team_orders,
            UNIQUE(store_id,order_id,group_name),
            UNIQUE(store_id,grid_id)
        )
    """)
    op.execute("""
        CREATE TABLE team_cancellations(
            store_id uuid, order_id uuid, line_id uuid,
            adjustment_id uuid, actor uuid NOT NULL, joint boolean NOT NULL,
            cancelled_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY(store_id,order_id,line_id),
            UNIQUE(store_id,order_id,adjustment_id),
            FOREIGN KEY(store_id,order_id,line_id) REFERENCES team_lines,
            FOREIGN KEY(store_id,actor) REFERENCES members,
            FOREIGN KEY(store_id,order_id,adjustment_id) REFERENCES payment_adjustments,
            CHECK(joint OR adjustment_id IS NOT NULL)
        )
    """)
    for table in ("team_orders", "team_lines", "team_cancellations"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY in_store ON {table} TO grade_schema
            USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
            WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        """)


def open_sale() -> None:
    op.execute("""
        CREATE FUNCTION team_open(shop uuid,campaign uuid,member uuid,expected bigint,prices jsonb)
        RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            person uuid;
            offer jsonb;
            selected jsonb;
            contract jsonb;
            deadline timestamptz;
            ord uuid;
        BEGIN
            person:=public.require_campaign_actor(shop);
            SELECT c.rules,c.closes_at INTO offer,deadline FROM public.campaigns c
            WHERE c.store_id=shop AND c.id=campaign AND c.phase='open' FOR NO KEY UPDATE;
            IF NOT FOUND THEN RETURN NULL; END IF;
            SELECT m.choices INTO selected FROM public.campaign_members m
            JOIN public.roster_assignments r ON r.store_id=m.store_id
                AND r.campaign_id=m.campaign_id AND r.member_id=m.id AND r.released_at IS NULL
            WHERE m.store_id=shop AND m.campaign_id=campaign AND m.id=member
                AND m.actor=person AND m.revision=expected
                AND r.number=(m.choices->>'number')::integer FOR NO KEY UPDATE OF m;
            IF NOT FOUND OR clock_timestamp()>=deadline THEN RETURN NULL; END IF;
            SELECT jsonb_object_agg(p.key,p.value) INTO contract
            FROM jsonb_each(offer->'prices') p WHERE selected->'sizes' ? p.key;
            IF contract IS NULL OR prices IS DISTINCT FROM contract THEN RETURN NULL; END IF;
            INSERT INTO public.team_orders(store_id,campaign_id,member_id,revision)
            VALUES(shop,campaign,member,expected)
            ON CONFLICT(store_id,campaign_id,member_id) DO NOTHING RETURNING order_id INTO ord;
            IF NOT FOUND THEN
                SELECT o.order_id INTO ord FROM public.team_orders o
                WHERE o.store_id=shop AND o.campaign_id=campaign
                    AND o.member_id=member AND o.revision=expected;
                RETURN ord;
            END IF;
            INSERT INTO public.team_lines(store_id,order_id,group_name,unit_cents)
            SELECT shop,ord,p.key,p.value::bigint FROM jsonb_each_text(contract) p;
            RETURN ord;
        END $$
    """)


def intake() -> None:
    # Keep the stock path from 0023 intact. Only a valid first capture admits a team order.
    op.execute("ALTER FUNCTION payment_fulfillable(uuid,uuid) RENAME TO stock_fulfillable")
    op.execute("""
        CREATE FUNCTION payment_fulfillable(shop uuid,ord uuid) RETURNS boolean
        LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            campaign uuid;
            deadline timestamptz;
            accepted_at timestamptz;
        BEGIN
            SELECT o.campaign_id INTO campaign FROM public.team_orders o
            WHERE o.store_id=shop AND o.order_id=ord;
            IF NOT FOUND THEN RETURN public.stock_fulfillable(shop,ord); END IF;
            -- The coordinator already holds the campaign lock. An independent
            -- reconciler must retry rather than invert campaign/payment lock order.
            SELECT c.closes_at INTO deadline FROM public.campaigns c
            JOIN public.store_hosts h USING(store_id)
            WHERE c.store_id=shop AND c.id=campaign AND c.phase='open' AND h.active
            FOR NO KEY UPDATE OF c NOWAIT;
            accepted_at:=clock_timestamp();
            IF deadline IS NULL OR accepted_at>=deadline THEN RETURN false; END IF;
            UPDATE public.team_orders SET paid_at=accepted_at
            WHERE store_id=shop AND order_id=ord AND paid_at IS NULL;
            IF NOT FOUND THEN RETURN false; END IF;
            -- Both the browser and the reconciler admit pieces here. One accepted
            -- sale changes the grid once, regardless of the number of shirts.
            UPDATE public.campaigns c SET grid_revision=c.grid_revision+1
            WHERE c.store_id=shop AND c.id=campaign;
            RETURN true;
        END $$
    """)


# Both the grid and the number-release guard use the same financial decision.
# The caller joins the team order o to its principal charge t.
UNSETTLED = """
    t.state IN ('queued','pending','uncertain')
    OR EXISTS (
        SELECT FROM public.payment_adjustments a
        WHERE a.store_id=shop AND a.order_id=o.order_id AND NOT EXISTS (
            SELECT FROM public.payment_attempts r
            WHERE r.store_id=shop AND r.order_id=o.order_id
                AND r.adjustment_id=a.id AND r.state='refunded'
        )
    ) OR EXISTS (
        SELECT FROM public.payment_movements x
        WHERE x.store_id=shop AND x.order_id=o.order_id
            AND x.action IN ('dispute','release_dispute')
        HAVING sum(CASE x.action WHEN 'dispute' THEN x.amount ELSE -x.amount END)>0
    )
"""


def guards() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION campaign_has_sale(shop uuid,campaign uuid,member uuid)
        RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path=pg_catalog,pg_temp AS $$
            SELECT EXISTS(SELECT FROM public.team_orders o
                WHERE o.store_id=shop AND o.campaign_id=campaign AND o.member_id=member)
        $$
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION campaign_charge_expired(shop uuid,campaign uuid,member uuid)
        RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path=pg_catalog,pg_temp AS $$
            SELECT EXISTS(
                SELECT FROM public.team_orders o
                WHERE o.store_id=shop AND o.campaign_id=campaign AND o.member_id=member
                    AND o.paid_at IS NULL AND (
                        SELECT t.state FROM public.payment_attempts t
                        WHERE t.store_id=shop AND t.order_id=o.order_id AND t.adjustment_id IS NULL
                        ORDER BY t.sequence_no DESC LIMIT 1
                    ) IN ('expired','failed')
            )
        $$
    """)
    op.execute(f"""
        CREATE OR REPLACE FUNCTION campaign_owes_pieces(shop uuid,campaign uuid,member uuid)
        RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path=pg_catalog,pg_temp AS $$
            SELECT EXISTS(
                SELECT FROM public.team_orders o
                JOIN public.payment_attempts t USING(store_id,order_id)
                WHERE o.store_id=shop AND o.campaign_id=campaign AND o.member_id=member
                  AND t.adjustment_id IS NULL AND (
                    ({UNSETTLED})
                    OR (o.paid_at IS NOT NULL AND EXISTS (
                        SELECT FROM public.team_lines l
                        LEFT JOIN public.team_cancellations v ON v.store_id=l.store_id
                            AND v.order_id=l.order_id AND v.line_id=l.id
                        WHERE l.store_id=shop AND l.order_id=o.order_id AND v.line_id IS NULL
                    ))
                  )
            )
        $$
    """)


def facts() -> None:
    op.execute(f"""
        CREATE FUNCTION team_sales_for(shop uuid,campaign uuid)
        RETURNS SETOF jsonb LANGUAGE plpgsql SECURITY DEFINER
        SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            person uuid;
            leader uuid;
            editor boolean;
        BEGIN
            person:=public.require_campaign_actor(shop);
            editor:=public.campaign_editor(shop,person);
            SELECT c.captain INTO leader FROM public.campaigns c
            WHERE c.store_id=shop AND c.id=campaign;
            IF NOT FOUND OR (NOT editor AND leader IS DISTINCT FROM person AND NOT EXISTS (
                SELECT FROM public.campaign_members m WHERE m.store_id=shop
                    AND m.campaign_id=campaign AND m.actor=person
            )) THEN RAISE insufficient_privilege; END IF;

            -- Teammates see opaque grid references, never payment or cancellation keys.
            RETURN QUERY SELECT jsonb_build_object(
                'order_id',CASE WHEN editor OR m.actor=person THEN o.order_id END,
                'member_id',o.member_id,'revision',o.revision,'paid',o.paid_at IS NOT NULL,
                'can_issue',m.actor=person AND c.phase='open' AND c.closes_at>clock_timestamp()
                    AND p.suspension IS NULL AND t.state IN ('queued','pending','uncertain'),
                'blocked',({UNSETTLED}),
                'lines',(
                    SELECT jsonb_agg(jsonb_build_object(
                        'id',CASE WHEN editor OR m.actor=person THEN l.id ELSE l.grid_id END,
                        'group',l.group_name,'cancelled',v.line_id IS NOT NULL,
                        'unit_cents',CASE WHEN editor OR m.actor=person THEN l.unit_cents END
                    ) ORDER BY l.group_name)
                    FROM public.team_lines l LEFT JOIN public.team_cancellations v
                        ON v.store_id=l.store_id AND v.order_id=l.order_id AND v.line_id=l.id
                    WHERE l.store_id=shop AND l.order_id=o.order_id)
            )
            FROM public.team_orders o JOIN public.campaigns c
                ON c.store_id=o.store_id AND c.id=o.campaign_id
            JOIN public.campaign_members m ON m.store_id=o.store_id
                AND m.campaign_id=o.campaign_id AND m.id=o.member_id
            JOIN public.payment_orders p ON p.store_id=o.store_id AND p.order_id=o.order_id
            JOIN public.payment_attempts t ON t.store_id=o.store_id AND t.order_id=o.order_id
                AND t.adjustment_id IS NULL
            WHERE o.store_id=shop AND o.campaign_id=campaign ORDER BY o.order_id;
        END $$
    """)


def expire_due() -> None:
    op.execute("""
        CREATE FUNCTION team_expire_due(shop uuid,campaign uuid)
        RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            current_phase text;
            deadline timestamptz;
            pending record;
        BEGIN
            PERFORM public.require_catalog_publisher(shop,public.require_campaign_actor(shop));
            SELECT c.phase,c.closes_at INTO current_phase,deadline FROM public.campaigns c
            WHERE c.store_id=shop AND c.id=campaign FOR NO KEY UPDATE;
            IF NOT FOUND OR deadline>clock_timestamp() THEN RETURN NULL; END IF;
            -- Expire only the original charge. A pending refund must keep its own task.
            FOR pending IN
                SELECT p.order_id,p.total_cents,t.id FROM public.team_orders o
                JOIN public.payment_orders p USING(store_id,order_id)
                JOIN public.payment_attempts t USING(store_id,order_id)
                WHERE o.store_id=shop AND o.campaign_id=campaign
                    AND t.adjustment_id IS NULL AND t.state IN ('queued','pending','uncertain')
                ORDER BY p.order_id FOR NO KEY UPDATE OF p
            LOOP
                IF NOT public.payment_charge_event(shop,pending.order_id,'expire',pending.id,
                    gen_random_uuid(),pending.total_cents) THEN
                    RAISE EXCEPTION 'Charge cannot expire' USING ERRCODE='23514';
                END IF;
            END LOOP;
            RETURN current_phase;
        END $$
    """)


def cancellation() -> None:
    op.execute("""
        CREATE FUNCTION team_void(shop uuid,campaign uuid,ord uuid,line uuid,
            claim uuid,closing boolean) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            person uuid;
            price bigint;
            balance jsonb;
        BEGIN
            person:=public.require_campaign_actor(shop);
            PERFORM public.require_catalog_publisher(shop,person);
            SELECT l.unit_cents INTO price FROM public.team_orders o
            JOIN public.campaigns c ON c.store_id=o.store_id AND c.id=o.campaign_id
            JOIN public.team_lines l ON l.store_id=o.store_id AND l.order_id=o.order_id
            WHERE o.store_id=shop AND o.campaign_id=campaign AND o.order_id=ord
                AND o.paid_at IS NOT NULL AND l.id=line AND (
                    (NOT closing AND c.phase IN ('open','review')) OR
                    (closing AND c.phase='refunding' AND c.closes_at<=clock_timestamp()
                        AND c.rules->>'policy'='joint_refund')
                ) FOR NO KEY UPDATE OF c;
            IF NOT FOUND THEN RETURN false; END IF;
            IF claim IS NOT NULL THEN
                IF NOT EXISTS (
                    SELECT FROM public.payment_adjustments a
                    WHERE a.store_id=shop AND a.order_id=ord AND a.id=claim
                        AND a.line_id=line AND a.reason='cancel' AND a.quantity=1
                        AND (a.amount=price OR (closing AND a.amount<price))
                ) THEN RETURN false; END IF;
            ELSE
                -- A prior discount may cover an entire item at joint cancellation.
                balance:=public.payment_read(shop,ord)->'balance';
                IF NOT closing OR balance IS NULL OR (balance->>'disputed')::bigint>0
                    OR (balance->>'captured')::bigint <>
                        (balance->>'refunded')::bigint + (balance->>'pending')::bigint
                    THEN RETURN false; END IF;
            END IF;
            INSERT INTO public.team_cancellations(
                store_id,order_id,line_id,adjustment_id,actor,joint)
            VALUES(shop,ord,line,claim,person,closing);
            RETURN true;
        END $$
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve as vendas. Use migração corretiva ou restauração.")
