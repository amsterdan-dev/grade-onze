"""Revocable team invitations for readers. Issuance is a local-only grant."""

from alembic import op

revision = "0010_team"
down_revision = "0009_enrollment"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE team_invites(
            delivery uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            store_id uuid NOT NULL,
            owner_id uuid NOT NULL,
            owner_revision bigint NOT NULL CHECK (owner_revision>0),
            recipient text NOT NULL CHECK (recipient=lower(recipient)),
            proof bytea UNIQUE CHECK(octet_length(proof)=32),
            issued_at timestamptz NOT NULL,
            issued_by name NOT NULL DEFAULT session_user,
            expires_at timestamptz NOT NULL CHECK(expires_at>issued_at),
            closed_at timestamptz,
            closed_by name,
            reason text CHECK(reason IN ('operator','delivery_failed','expired','replaced',
                'suspended','identity_changed','restored','accepted')),
            member_id uuid,
            FOREIGN KEY(store_id,owner_id) REFERENCES members(store_id,actor),
            FOREIGN KEY(store_id,member_id) REFERENCES members(store_id,actor),
            CHECK((proof IS NULL)=(closed_at IS NOT NULL)),
            CHECK((proof IS NULL)=(closed_by IS NOT NULL)),
            CHECK((proof IS NULL)=(reason IS NOT NULL)),
            CHECK((member_id IS NOT NULL)=(reason IS NOT DISTINCT FROM 'accepted'))
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX team_pending ON team_invites(store_id,recipient)
        WHERE proof IS NOT NULL
    """)
    op.execute("CREATE INDEX team_recent ON team_invites(store_id,issued_at DESC)")
    op.execute("ALTER TABLE team_invites ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE team_invites FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY team_per_store ON team_invites TO grade_schema
        USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
    """)
    issue_and_revoke()
    enrollment()
    invalidation()


def issue_and_revoke() -> None:
    op.execute("""
        CREATE FUNCTION issue_team_invite(
            requested uuid,expected text,mailbox text,fingerprint bytea
        ) RETURNS TABLE(outcome text,delivery uuid)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            shop uuid;
            owner_actor uuid;
            version bigint;
            issued timestamptz;
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
        BEGIN
            SELECT h.store_id INTO shop FROM public.store_hosts h
            JOIN public.seller_reviews r USING(store_id)
            JOIN public.seller_applications a USING(protocol)
            WHERE r.protocol=requested AND r.verdict='approved' AND a.status='approved'
              AND h.active AND h.host=expected AND h.host=a.address
              AND h.host ~ '^[a-z0-9-]+[.]localhost$' AND octet_length(fingerprint)=32
              AND mailbox=lower(mailbox) AND length(mailbox)<=254
              AND mailbox ~ '^[^@,[:space:]]+@[a-z0-9.-]+[.]test$'
            FOR UPDATE OF h;
            IF NOT FOUND THEN RETURN; END IF;
            PERFORM set_config('app.store_id',shop::text,true);

            SELECT o.actor,m.access_revision INTO owner_actor,version
            FROM public.store_owners o JOIN public.members m USING(store_id,actor)
            WHERE o.store_id=shop AND m.active AND m.password_hash<>'!pending'
            FOR SHARE OF o,m;
            IF NOT FOUND OR EXISTS (SELECT FROM public.members
                    WHERE store_id=shop AND email=mailbox) THEN
                PERFORM set_config('app.store_id',previous_context,true);
                RETURN;
            END IF;
            issued:=clock_timestamp();
            IF EXISTS (SELECT FROM public.team_invites WHERE store_id=shop AND recipient=mailbox
                    AND issued_at>issued-interval '1 minute')
               OR (SELECT count(*) FROM public.team_invites WHERE store_id=shop
                   AND recipient=mailbox AND issued_at>issued-interval '15 minutes')>=3
               OR (SELECT count(*) FROM public.team_invites WHERE store_id=shop
                   AND issued_at>issued-interval '15 minutes')>=30 THEN
                PERFORM set_config('app.store_id',previous_context,true);
                RETURN QUERY SELECT 'limited'::text,NULL::uuid;
                RETURN;
            END IF;
            UPDATE public.team_invites SET proof=NULL,closed_at=issued,closed_by=session_user,
                reason=CASE WHEN expires_at<=issued THEN 'expired' ELSE 'replaced' END
            WHERE store_id=shop AND recipient=mailbox AND proof IS NOT NULL;
            RETURN QUERY
                INSERT INTO public.team_invites AS i
                    (store_id,owner_id,owner_revision,recipient,proof,issued_at,expires_at)
                VALUES (shop,owner_actor,version,mailbox,fingerprint,
                        issued,issued+interval '30 minutes')
                RETURNING 'issued'::text,i.delivery;
            PERFORM set_config('app.store_id',previous_context,true);
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION issue_team_invite(uuid,text,text,bytea) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION revoke_team_invite(
            requested uuid,expected text,mailbox text,failed_delivery uuid
        ) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            shop uuid;
            changed boolean;
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
        BEGIN
            SELECT h.store_id INTO shop FROM public.store_hosts h
            JOIN public.seller_reviews r USING(store_id)
            WHERE h.host=expected AND r.protocol=requested AND r.verdict='approved'
            FOR UPDATE OF h;
            IF NOT FOUND THEN RETURN false; END IF;
            PERFORM set_config('app.store_id',shop::text,true);
            UPDATE public.team_invites SET proof=NULL,closed_at=clock_timestamp(),
                closed_by=session_user,
                reason=CASE WHEN failed_delivery IS NULL THEN 'operator' ELSE 'delivery_failed' END
            WHERE store_id=shop AND recipient=mailbox AND proof IS NOT NULL
              AND (failed_delivery IS NULL OR delivery=failed_delivery);
            changed:=FOUND;
            PERFORM set_config('app.store_id',previous_context,true);
            RETURN changed;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION revoke_team_invite(uuid,text,text,uuid) FROM PUBLIC")


def enrollment() -> None:
    op.execute("""
        CREATE FUNCTION team_candidate(expected text,fingerprint bytea)
        RETURNS boolean LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT EXISTS (
                SELECT FROM public.team_invites i JOIN public.store_hosts h USING(store_id)
                JOIN public.store_owners o USING(store_id)
                JOIN public.members m USING(store_id,actor)
                WHERE i.store_id=nullif(current_setting('app.store_id',true),'')::uuid
                  AND h.host=expected AND h.active AND i.proof=fingerprint
                  AND i.owner_id=o.actor AND m.active AND m.access_revision=i.owner_revision
                  AND i.expires_at>clock_timestamp()
                  AND NOT EXISTS (SELECT FROM public.members p
                      WHERE p.store_id=i.store_id AND p.email=i.recipient)
            )
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION team_candidate(text,bytea) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION enroll_team(expected text,fingerprint bytea,encoded text)
        RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            shop uuid:=nullif(current_setting('app.store_id',true),'')::uuid;
            mailbox text;
            person uuid:=gen_random_uuid();
        BEGIN
            IF encoded IS NULL OR length(encoded) NOT BETWEEN 56 AND 255
              OR NOT starts_with(encoded,'$argon2id$v=19$') THEN RETURN false; END IF;
            IF public.resolve_active_host(expected) IS DISTINCT FROM shop OR shop IS NULL
                THEN RETURN false; END IF;
            PERFORM FROM public.store_owners o JOIN public.members m USING(store_id,actor)
            WHERE o.store_id=shop AND m.active FOR SHARE OF o,m;
            IF NOT FOUND THEN RETURN false; END IF;
            SELECT recipient INTO mailbox FROM public.team_invites
            WHERE store_id=shop AND proof=fingerprint FOR UPDATE;
            IF NOT FOUND OR NOT public.team_candidate(expected,fingerprint) THEN
                RETURN false;
            END IF;
            INSERT INTO public.members(store_id,actor,email,password_hash,active,can_edit)
            VALUES(shop,person,mailbox,encoded,true,false)
            ON CONFLICT (store_id,email) DO NOTHING;
            IF NOT FOUND THEN RETURN false; END IF;
            UPDATE public.team_invites SET proof=NULL,reason='accepted',member_id=person,
                closed_by=session_user,closed_at=clock_timestamp()
            WHERE store_id=shop AND proof=fingerprint;
            RETURN true;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION enroll_team(text,bytea,text) FROM PUBLIC")
    op.execute("""
        GRANT EXECUTE ON FUNCTION team_candidate(text,bytea),
            enroll_team(text,bytea,text) TO grade_app
    """)


def invalidation() -> None:
    op.execute("""
        CREATE FUNCTION invalidate_team_invites() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
            affected uuid;
        BEGIN
            IF TG_TABLE_NAME='members' THEN affected:=OLD.actor; END IF;
            PERFORM set_config('app.store_id',OLD.store_id::text,true);
            UPDATE public.team_invites SET proof=NULL,closed_at=clock_timestamp(),
                closed_by=session_user,reason=TG_ARGV[0]
            WHERE store_id=OLD.store_id AND proof IS NOT NULL
              AND (affected IS NULL OR owner_id=affected);
            PERFORM set_config('app.store_id',previous_context,true);
            RETURN NULL;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION invalidate_team_invites() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER close_team_on_suspension AFTER UPDATE ON store_hosts
        FOR EACH ROW WHEN ((OLD.active AND NOT NEW.active) OR OLD.host<>NEW.host)
        EXECUTE FUNCTION invalidate_team_invites('suspended')
    """)
    op.execute("""
        CREATE TRIGGER close_team_on_membership_change AFTER UPDATE ON members
        FOR EACH ROW WHEN (OLD.access_revision<>NEW.access_revision)
        EXECUTE FUNCTION invalidate_team_invites('identity_changed')
    """)
    op.execute("""
        CREATE TRIGGER close_team_on_transfer AFTER UPDATE OR DELETE ON store_owners
        FOR EACH ROW EXECUTE FUNCTION invalidate_team_invites('identity_changed')
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve o histórico de convites e os vínculos criados.")
