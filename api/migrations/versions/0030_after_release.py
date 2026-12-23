"""Preserve the original sale while accounting for a suspended production order."""

from alembic import op

revision = "0030_after_release"
down_revision = "0029_factory"

# A joint refund without an order still needs the contractual deadline. Once an order
# exists, waiting out the clock alone can never substitute for workshop confirmation.
CAN_COMPENSATE = """
    coalesce((
        SELECT f.state='suspended' AND f.compensated FROM public.factory_orders f
        WHERE f.store_id=shop AND f.campaign_id=campaign
    ), c.closes_at<=clock_timestamp())
"""


def upgrade() -> None:
    op.execute(f"""
        CREATE OR REPLACE FUNCTION team_expire_due(shop uuid,campaign uuid)
        RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            current_phase text;
            pending record;
        BEGIN
            PERFORM public.require_catalog_publisher(shop,public.require_campaign_actor(shop));
            SELECT c.phase INTO current_phase FROM public.campaigns c
            WHERE c.store_id=shop AND c.id=campaign FOR NO KEY UPDATE;
            IF NOT FOUND THEN RETURN NULL; END IF;
            IF NOT EXISTS (
                SELECT FROM public.campaigns c WHERE c.store_id=shop AND c.id=campaign
                    AND CASE WHEN current_phase='refunding' THEN ({CAN_COMPENSATE})
                             ELSE c.closes_at<=clock_timestamp() END
            ) THEN RETURN NULL; END IF;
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
    op.execute(f"""
        CREATE OR REPLACE FUNCTION team_void(shop uuid,campaign uuid,ord uuid,line uuid,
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
                    (NOT closing AND c.phase IN ('open','review','released')) OR
                    (closing AND c.phase='refunding' AND c.rules->>'policy'='joint_refund'
                        AND ({CAN_COMPENSATE}))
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
    op.execute("REVOKE ALL ON FUNCTION team_expire_due(uuid,uuid) FROM PUBLIC")
    op.execute("REVOKE ALL ON FUNCTION team_void(uuid,uuid,uuid,uuid,uuid,boolean) FROM PUBLIC")


def downgrade() -> None:
    raise RuntimeError("Preserve a bancada. Use migração corretiva ou restauração.")
