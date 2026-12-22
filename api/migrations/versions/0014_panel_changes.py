"""Bind a fresh WebAuthn assertion to one confirmed team decision."""

from alembic import op

revision = "0014_panel_changes"
down_revision = "0013_team_passkeys"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE team_previews (
            ticket uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            store_id uuid NOT NULL,
            token text NOT NULL,
            host text NOT NULL,
            actor uuid NOT NULL,
            generation bigint NOT NULL,
            access_revision bigint NOT NULL,
            member_id uuid NOT NULL,
            member_revision bigint NOT NULL,
            expires_at timestamptz NOT NULL,
            trial_id uuid UNIQUE,
            desired text CHECK(desired IN ('reader','editor','inactive','owner')),
            reference text CHECK(reference ~ '^FIC-[0-9]{6}$'),
            UNIQUE(store_id,token,member_id),
            FOREIGN KEY(store_id,token) REFERENCES sessions(store_id,token) ON DELETE CASCADE,
            FOREIGN KEY(store_id,actor) REFERENCES members(store_id,actor),
            FOREIGN KEY(store_id,member_id) REFERENCES members(store_id,actor),
            CHECK(actor<>member_id),
            CHECK(num_nonnulls(trial_id,desired,reference) IN (0,3))
        )
    """)
    op.execute("ALTER TABLE team_previews ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE team_previews FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant ON team_previews TO grade_schema
        USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
    """)
    # Existing 0013 installations may already have granted the original functions.
    # Keep their counter and trial logic private to the purpose-specific entry points.
    op.execute("""
        REVOKE EXECUTE ON FUNCTION
            issue_team_key_trial(text,text,uuid,bigint,uuid,bytea,boolean),
            finish_team_key_trial(text,text,uuid,bigint,uuid,bytea,bytea,bigint,bigint)
        FROM grade_app
    """)
    roster()
    preview()
    issue()
    apply()


def roster() -> None:
    op.execute("""
        CREATE FUNCTION finish_panel_roster(expected text,sid text,principal uuid,
            epoch bigint,trial uuid,identifier bytea,material bytea,prior bigint,observed bigint)
        RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            p record;
            deadline timestamptz;
            result jsonb;
        BEGIN
            SELECT * INTO p FROM public.team_key_principal(expected,sid)
            WHERE person=principal AND authority=epoch;
            IF NOT FOUND OR EXISTS (
                SELECT FROM public.team_previews t
                WHERE t.store_id=p.shop AND t.token=sid AND t.trial_id=trial
            ) THEN RETURN NULL; END IF;
            IF public.finish_team_key_trial(expected,sid,principal,epoch,trial,
                identifier,material,prior,observed) IS NULL THEN RETURN NULL; END IF;
            IF material IS NOT NULL THEN RETURN '[]'::jsonb; END IF;

            deadline:=clock_timestamp()+interval '60 seconds';
            WITH issued AS (
                INSERT INTO public.team_previews(store_id,token,host,actor,generation,
                    access_revision,member_id,member_revision,expires_at)
                SELECT p.shop,sid,expected,p.person,p.authority,p.revision,
                       m.actor,m.access_revision,deadline
                FROM public.members m
                WHERE m.store_id=p.shop AND m.active AND m.actor<>p.person
                RETURNING ticket,store_id,member_id
            )
            SELECT coalesce(jsonb_agg(jsonb_build_object(
                'email',m.email,'role',CASE WHEN m.can_edit THEN 'editor' ELSE 'viewer' END,
                'preview',i.ticket
            ) ORDER BY m.email),'[]'::jsonb)
            INTO result
            FROM issued i JOIN public.members m
            ON m.store_id=i.store_id AND m.actor=i.member_id;
            RETURN result;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION finish_panel_roster(
            text,text,uuid,bigint,uuid,bytea,bytea,bigint,bigint
        ) FROM PUBLIC
    """)


def preview() -> None:
    op.execute("""
        CREATE FUNCTION panel_preview(expected text,sid text,candidate uuid)
        RETURNS TABLE(protocol uuid,owner_id uuid,owner_revision bigint,generation bigint,
                      member_id uuid,member_revision bigint,recipient text,prior text)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT r.protocol,t.actor,t.access_revision,t.generation,
                   t.member_id,t.member_revision,m.email,
                   CASE WHEN m.can_edit THEN 'editor' ELSE 'reader' END
            FROM public.team_key_principal(expected,sid) p
            JOIN public.team_previews t ON t.store_id=p.shop AND t.actor=p.person
            JOIN public.seller_reviews r ON r.store_id=t.store_id AND r.verdict='approved'
            JOIN public.members m ON m.store_id=t.store_id AND m.actor=t.member_id
            WHERE t.ticket=candidate AND t.host=expected AND t.token=sid
              AND t.generation=p.authority AND t.access_revision=p.revision
              AND t.trial_id IS NULL AND t.expires_at>clock_timestamp()
              AND m.active AND m.access_revision=t.member_revision AND right(m.email,5)='.test'
            FOR SHARE OF m
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION panel_preview(text,text,uuid) FROM PUBLIC")


def issue() -> None:
    op.execute("""
        CREATE FUNCTION issue_panel_trial(expected text,sid text,principal uuid,
            epoch bigint,trial uuid,nonce bytea,enroll boolean,candidate uuid,
            requested text,code text) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            shop uuid:=nullif(current_setting('app.store_id',true),'')::uuid;
        BEGIN
            IF candidate IS NULL THEN
                IF octet_length(nonce) IS DISTINCT FROM 64
                  OR requested IS NOT NULL OR code IS NOT NULL THEN RETURN false; END IF;
            ELSE
                IF enroll IS NOT FALSE OR octet_length(nonce) IS DISTINCT FROM 96
                  OR requested IS NULL OR requested NOT IN ('reader','editor','inactive','owner')
                  OR code IS NULL OR code !~ '^FIC-[0-9]{6}$' THEN RETURN false; END IF;
                PERFORM FROM public.panel_preview(expected,sid,candidate) p
                WHERE p.owner_id=principal AND p.generation=epoch AND p.prior<>requested;
                IF NOT FOUND THEN RETURN false; END IF;
            END IF;
            IF NOT public.issue_team_key_trial(expected,sid,principal,epoch,trial,nonce,enroll)
              THEN RETURN false; END IF;
            -- A replacement abandons the old roster and any pending decision.
            DELETE FROM public.team_previews
            WHERE store_id=shop AND token=sid AND ticket IS DISTINCT FROM candidate;
            IF candidate IS NOT NULL THEN
                UPDATE public.team_previews SET trial_id=trial,desired=requested,reference=code
                WHERE store_id=shop AND token=sid AND ticket=candidate AND trial_id IS NULL;
                IF NOT FOUND THEN RAISE EXCEPTION 'Team preview changed'; END IF;
            END IF;
            RETURN true;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION issue_panel_trial(
            text,text,uuid,bigint,uuid,bytea,boolean,uuid,text,text
        ) FROM PUBLIC
    """)


def apply() -> None:
    op.execute("""
        CREATE FUNCTION lock_panel_host(expected text) RETURNS uuid
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT h.store_id FROM public.store_hosts h
            WHERE h.host=expected AND h.active AND h.host ~ '^[a-z0-9-]+[.]localhost$'
            FOR UPDATE OF h
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION lock_panel_host(text) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION finish_panel_change(expected text,sid text,principal uuid,
            epoch bigint,trial uuid,identifier bytea,prior bigint,observed bigint,
            candidate uuid,requested text) RETURNS text
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            intent record;
        BEGIN
            -- The preview deadline governs issuance. The trial now has its own 120 seconds.
            SELECT t.*,r.protocol,m.email INTO intent
            FROM public.team_previews t
            JOIN public.seller_reviews r ON r.store_id=t.store_id AND r.verdict='approved'
            JOIN public.members m ON m.store_id=t.store_id AND m.actor=t.member_id
            WHERE t.store_id=nullif(current_setting('app.store_id',true),'')::uuid
              AND t.ticket=candidate AND t.trial_id=trial AND t.desired=requested
              AND t.host=expected AND t.token=sid AND t.actor=principal AND t.generation=epoch
              AND m.active AND m.access_revision=t.member_revision
            FOR UPDATE OF t,m;
            IF NOT FOUND THEN RETURN NULL; END IF;
            IF public.finish_team_key_trial(expected,sid,principal,epoch,trial,
                identifier,NULL,prior,observed) IS NULL THEN RETURN NULL; END IF;
            DELETE FROM public.team_previews WHERE ticket=candidate;
            -- A transfer deletes both sessions. Keep the decision in the durable 0011 journal.
            IF public.apply_team_change(intent.protocol,expected,principal,intent.access_revision,
                epoch,intent.member_id,intent.member_revision,intent.email,
                intent.desired,intent.reference) THEN RETURN intent.reference; END IF;
            RETURN NULL;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION finish_panel_change(
            text,text,uuid,bigint,uuid,bytea,bigint,bigint,uuid,text
        ) FROM PUBLIC
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve as decisões confirmadas e as revogações das sessões.")
