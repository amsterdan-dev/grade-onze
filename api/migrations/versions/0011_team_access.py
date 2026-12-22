"""Record confirmed team decisions. Only local provisioning enables the simulator."""

from alembic import op

revision = "0011_team_access"
down_revision = "0010_team"


def upgrade() -> None:
    op.execute("""
        ALTER TABLE store_owners ADD COLUMN generation bigint NOT NULL DEFAULT 1
    """)
    op.execute("""
        CREATE TABLE team_changes(
            store_id uuid NOT NULL,
            reference text CHECK(reference ~ '^FIC-[0-9]{6}$'),
            owner_id uuid NOT NULL,
            owner_revision bigint NOT NULL,
            generation bigint NOT NULL,
            member_id uuid NOT NULL,
            member_revision bigint NOT NULL,
            prior text NOT NULL CHECK(prior IN ('reader','editor')),
            result text NOT NULL CHECK(result IN ('reader','editor','inactive','owner')),
            recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            operator name NOT NULL DEFAULT session_user,
            PRIMARY KEY(store_id,reference),
            FOREIGN KEY(store_id,owner_id) REFERENCES members(store_id,actor),
            FOREIGN KEY(store_id,member_id) REFERENCES members(store_id,actor),
            CHECK(prior<>result AND owner_id<>member_id)
        )
    """)
    op.execute("ALTER TABLE team_changes ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE team_changes FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY team_journal ON team_changes TO grade_schema
        USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
    """)
    rotate_authority()
    preview_and_receipt()
    apply_change()


def rotate_authority() -> None:
    # Even a transfer between two readers changes the authority of both sessions.
    op.execute("""
        CREATE FUNCTION rotate_store_owner() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
        BEGIN
            NEW.generation:=OLD.generation+1;
            IF OLD.actor<>NEW.actor THEN
                PERFORM set_config('app.store_id',OLD.store_id::text,true);
                UPDATE public.members SET can_edit=false WHERE store_id=OLD.store_id
                    AND actor IN (OLD.actor,NEW.actor) AND can_edit;
                DELETE FROM public.sessions WHERE store_id=OLD.store_id
                    AND actor IN (OLD.actor,NEW.actor);
                PERFORM set_config('app.store_id',previous_context,true);
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION rotate_store_owner() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER rotate_store_owner BEFORE UPDATE OF actor ON store_owners
        FOR EACH ROW EXECUTE FUNCTION rotate_store_owner()
    """)
    op.execute("""
        CREATE OR REPLACE TRIGGER close_team_on_transfer
        AFTER UPDATE OF actor OR DELETE ON store_owners
        FOR EACH ROW EXECUTE FUNCTION invalidate_team_invites('identity_changed')
    """)
    op.execute("""
        CREATE FUNCTION invalidate_team_preview() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
        BEGIN
            PERFORM set_config('app.store_id',OLD.store_id::text,true);
            UPDATE public.store_owners SET generation=generation+1 WHERE store_id=OLD.store_id;
            PERFORM set_config('app.store_id',previous_context,true);
            RETURN NULL;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION invalidate_team_preview() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER invalidate_team_preview AFTER UPDATE ON store_hosts
        FOR EACH ROW WHEN ((OLD.active AND NOT NEW.active) OR OLD.host<>NEW.host)
        EXECUTE FUNCTION invalidate_team_preview()
    """)


def preview_and_receipt() -> None:
    op.execute("""
        CREATE FUNCTION inspect_team(
            requested uuid,expected text,principal text,recipient text
        ) RETURNS TABLE(owner_id uuid,owner_revision bigint,generation bigint,
                        member_id uuid,member_revision bigint,can_edit boolean)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            shop uuid;
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
        BEGIN
            SELECT h.store_id INTO shop FROM public.store_hosts h
            JOIN public.seller_reviews r USING(store_id)
            WHERE h.host=expected AND h.active AND h.host ~ '^[a-z0-9-]+[.]localhost$'
              AND r.protocol=requested AND r.verdict='approved'
              AND right(principal,5)='.test' AND right(recipient,5)='.test'
            FOR SHARE OF h;
            IF NOT FOUND THEN RETURN; END IF;
            PERFORM set_config('app.store_id',shop::text,true);
            RETURN QUERY SELECT o.actor,a.access_revision,o.generation,
                                b.actor,b.access_revision,b.can_edit
                FROM public.store_owners o JOIN public.members a USING(store_id,actor)
                JOIN public.members b USING(store_id)
                WHERE o.store_id=shop AND a.active AND a.email=principal
                  AND b.active AND b.email=recipient AND b.actor<>o.actor;
            PERFORM set_config('app.store_id',previous_context,true);
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION inspect_team(uuid,text,text,text) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION team_receipt(requested uuid,expected text,code text,recipient text)
        RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            shop uuid;
            decision text;
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
        BEGIN
            SELECT h.store_id INTO shop FROM public.store_hosts h
            JOIN public.seller_reviews r USING(store_id)
            WHERE h.host=expected AND h.active AND h.host ~ '^[a-z0-9-]+[.]localhost$'
              AND r.protocol=requested AND r.verdict='approved' AND right(recipient,5)='.test'
            FOR SHARE OF h;
            IF NOT FOUND THEN RETURN NULL; END IF;
            PERFORM set_config('app.store_id',shop::text,true);
            SELECT c.result INTO decision FROM public.team_changes c
            JOIN public.members m ON m.store_id=c.store_id AND m.actor=c.member_id
            WHERE c.store_id=shop AND c.reference=code AND m.email=recipient;
            PERFORM set_config('app.store_id',previous_context,true);
            RETURN decision;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION team_receipt(uuid,text,text,text) FROM PUBLIC")


def apply_change() -> None:
    op.execute("""
        CREATE FUNCTION apply_team_change(
            requested uuid,expected text,principal uuid,owner_version bigint,
            expected_generation bigint,target uuid,member_version bigint,recipient text,
            desired text,code text
        ) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            shop uuid;
            prior_role text;
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
        BEGIN
            -- Lock the same host first as enrollment, session creation and suspension.
            SELECT h.store_id INTO shop FROM public.store_hosts h
            JOIN public.seller_reviews r USING(store_id)
            WHERE h.host=expected AND h.active AND h.host ~ '^[a-z0-9-]+[.]localhost$'
              AND r.protocol=requested AND r.verdict='approved' AND principal<>target
              AND desired IN ('reader','editor','inactive','owner')
              AND code ~ '^FIC-[0-9]{6}$' AND right(recipient,5)='.test'
            FOR UPDATE OF h;
            IF NOT FOUND THEN RETURN false; END IF;
            PERFORM set_config('app.store_id',shop::text,true);
            SELECT CASE WHEN b.can_edit THEN 'editor' ELSE 'reader' END INTO prior_role
            FROM public.store_owners o JOIN public.members a USING(store_id,actor)
            JOIN public.members b USING(store_id)
            WHERE o.store_id=shop AND o.actor=principal AND o.generation=expected_generation
              AND a.active AND a.access_revision=owner_version AND right(a.email,5)='.test'
              AND b.actor=target AND b.active AND b.access_revision=member_version
              AND b.email=recipient
            FOR UPDATE OF o,a,b;
            IF NOT FOUND OR desired=prior_role THEN
                PERFORM set_config('app.store_id',previous_context,true);
                RETURN false;
            END IF;
            INSERT INTO public.team_changes(store_id,reference,owner_id,owner_revision,
                generation,member_id,member_revision,prior,result)
            VALUES(shop,code,principal,owner_version,expected_generation,
                   target,member_version,prior_role,desired)
            ON CONFLICT (store_id,reference) DO NOTHING;
            IF NOT FOUND THEN
                PERFORM set_config('app.store_id',previous_context,true);
                RETURN false;
            END IF;
            IF desired='owner' THEN
                UPDATE public.store_owners SET actor=target WHERE store_id=shop AND actor=principal;
            ELSE
                UPDATE public.members SET active=(desired<>'inactive'),can_edit=(desired='editor')
                WHERE store_id=shop AND actor=target;
            END IF;
            IF NOT FOUND THEN RAISE EXCEPTION 'Membership changed'; END IF;
            PERFORM set_config('app.store_id',previous_context,true);
            RETURN true;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION apply_team_change(
            uuid,text,uuid,bigint,bigint,uuid,bigint,text,text,text
        ) FROM PUBLIC
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve o histórico e as revogações da equipe.")
