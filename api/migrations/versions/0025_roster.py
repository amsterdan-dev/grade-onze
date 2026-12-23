"""Keep a history of active and released numbers, separately from merchandise."""

from alembic import op

revision = "0025_roster"
down_revision = "0024_campaigns"


def upgrade() -> None:
    # Denormalize the campaign policy for the partial index. The composite FK
    # prevents a writer from quietly converting an exclusive number to a fan shirt.
    op.execute("""
        ALTER TABLE campaigns ADD CONSTRAINT roster_policy
            UNIQUE(store_id,id,exclusive_numbers)
    """)
    op.execute("""
        CREATE TABLE roster_assignments(
            store_id uuid,
            campaign_id uuid,
            id uuid DEFAULT gen_random_uuid(),
            member_id uuid NOT NULL,
            number integer NOT NULL CHECK(number BETWEEN 1 AND 99),
            exclusive_numbers boolean NOT NULL,
            assigned_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            released_at timestamptz,
            released_by uuid,
            reason text CHECK(reason IN ('changed','member','publisher','expired')),
            PRIMARY KEY(store_id,campaign_id,id),
            FOREIGN KEY(store_id,campaign_id,member_id)
                REFERENCES campaign_members(store_id,campaign_id,id),
            FOREIGN KEY(store_id,campaign_id,exclusive_numbers)
                REFERENCES campaigns(store_id,id,exclusive_numbers),
            CHECK((released_at IS NULL)=(released_by IS NULL)),
            CHECK((released_at IS NULL)=(reason IS NULL))
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX roster_current_member
        ON roster_assignments(store_id,campaign_id,member_id) WHERE released_at IS NULL
    """)
    op.execute("""
        CREATE UNIQUE INDEX roster_exclusive_number
        ON roster_assignments(store_id,campaign_id,number)
        WHERE exclusive_numbers AND released_at IS NULL
    """)
    op.execute("ALTER TABLE roster_assignments ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roster_assignments FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY in_store ON roster_assignments TO grade_schema
        USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
    """)
    read_numbers()
    assignment()
    release()
    for signature in (
        "roster_numbers(uuid,uuid)",
        "roster_assign(uuid,uuid,uuid,integer)",
        "roster_release(uuid,uuid,uuid)",
        "campaign_charge_expired(uuid,uuid,uuid)",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC")


def read_numbers() -> None:
    op.execute("""
        CREATE FUNCTION roster_numbers(shop uuid,campaign uuid)
        RETURNS TABLE(member_id uuid,number integer)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            person uuid;
            leader uuid;
        BEGIN
            person:=public.require_campaign_actor(shop);
            SELECT c.captain INTO leader FROM public.campaigns c
            WHERE c.store_id=shop AND c.id=campaign;
            IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
            IF leader IS DISTINCT FROM person AND NOT EXISTS (
                SELECT FROM public.campaign_members m
                WHERE m.store_id=shop AND m.campaign_id=campaign AND m.actor=person
            ) THEN
                PERFORM public.require_catalog_publisher(shop,person);
            END IF;
            RETURN QUERY SELECT a.member_id,a.number FROM public.roster_assignments a
            WHERE a.store_id=shop AND a.campaign_id=campaign AND a.released_at IS NULL;
        END $$
    """)


def assignment() -> None:
    op.execute("""
        CREATE FUNCTION roster_assign(shop uuid,campaign uuid,member uuid,requested integer)
        RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            person uuid;
            policy boolean;
            deadline timestamptz;
            prior integer;
            conflict text;
            accepted boolean:=true;
        BEGIN
            person:=public.require_campaign_actor(shop);
            SELECT c.exclusive_numbers,c.closes_at INTO policy,deadline FROM public.campaigns c
            WHERE c.store_id=shop AND c.id=campaign AND c.phase='open' FOR SHARE;
            IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
            PERFORM FROM public.campaign_members m
            WHERE m.store_id=shop AND m.campaign_id=campaign
                AND m.id=member AND m.actor=person FOR NO KEY UPDATE;
            IF NOT FOUND OR clock_timestamp()>=deadline THEN RAISE insufficient_privilege; END IF;
            SELECT a.number INTO prior FROM public.roster_assignments a
            WHERE a.store_id=shop AND a.campaign_id=campaign
                AND a.member_id=member AND a.released_at IS NULL;
            IF prior=requested THEN RETURN true; END IF;
            IF public.campaign_has_sale(shop,campaign,member) THEN RAISE insufficient_privilege;
            END IF;
            -- For reciprocal changes, acquire both occupied numbers in a common order.
            -- Initial claims for an empty slot compete directly on the unique index.
            IF policy AND prior IS NOT NULL THEN
                PERFORM FROM public.roster_assignments a
                WHERE a.store_id=shop AND a.campaign_id=campaign
                    AND a.number IN (prior,requested) AND a.released_at IS NULL
                ORDER BY a.number FOR UPDATE;
            END IF;
            BEGIN
                UPDATE public.roster_assignments a
                SET released_at=clock_timestamp(),released_by=person,reason='changed'
                WHERE a.store_id=shop AND a.campaign_id=campaign
                    AND a.member_id=member AND a.released_at IS NULL;
                INSERT INTO public.roster_assignments(
                    store_id,campaign_id,member_id,number,exclusive_numbers
                ) VALUES(shop,campaign,member,requested,policy);
            EXCEPTION WHEN unique_violation THEN
                GET STACKED DIAGNOSTICS conflict=CONSTRAINT_NAME;
                IF conflict<>'roster_exclusive_number' THEN RAISE; END IF;
                -- The subtransaction has restored this member's previous number.
                accepted:=false;
            END;
            IF clock_timestamp()>=deadline THEN RAISE insufficient_privilege; END IF;
            RETURN accepted;
        END $$
    """)


def release() -> None:
    # No campaign charges exist before the sales migration installs its guard.
    op.execute("""
        CREATE FUNCTION campaign_charge_expired(shop uuid,campaign uuid,member uuid)
        RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path=pg_catalog,pg_temp AS $$ SELECT false $$
    """)
    op.execute("""
        CREATE FUNCTION roster_release(shop uuid,campaign uuid,member uuid)
        RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            person uuid;
            owner_id uuid;
            phase_name text;
            deadline timestamptz;
            cause text;
        BEGIN
            person:=public.require_campaign_actor(shop);
            SELECT c.phase,c.closes_at INTO phase_name,deadline FROM public.campaigns c
            WHERE c.store_id=shop AND c.id=campaign AND c.phase IN ('open','review','refunding')
            FOR SHARE;
            IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
            SELECT m.actor INTO owner_id FROM public.campaign_members m
            WHERE m.store_id=shop AND m.campaign_id=campaign AND m.id=member FOR NO KEY UPDATE;
            IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
            IF public.campaign_owes_pieces(shop,campaign,member) THEN
                RAISE insufficient_privilege;
            END IF;
            IF person=owner_id AND phase_name='open' AND clock_timestamp()<deadline
                AND NOT public.campaign_has_sale(shop,campaign,member) THEN
                cause:='member';
            ELSIF person=owner_id AND public.campaign_charge_expired(shop,campaign,member) THEN
                cause:='expired';
            ELSE
                PERFORM public.require_catalog_publisher(shop,person);
                cause:=CASE WHEN clock_timestamp()>=deadline
                    AND NOT public.campaign_has_sale(shop,campaign,member)
                    THEN 'expired' ELSE 'publisher' END;
            END IF;
            UPDATE public.roster_assignments a
            SET released_at=clock_timestamp(),released_by=person,reason=cause
            WHERE a.store_id=shop AND a.campaign_id=campaign
                AND a.member_id=member AND a.released_at IS NULL;
            IF cause='member' AND clock_timestamp()>=deadline THEN
                RAISE insufficient_privilege;
            END IF;
        END $$
    """)


def downgrade() -> None:
    raise RuntimeError("A numeração tem histórico. Use migração corretiva ou restauração.")
