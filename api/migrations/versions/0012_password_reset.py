"""Local recovery for verified members only. Never store the original code."""

from alembic import op

revision = "0012_password_reset"
down_revision = "0011_team_access"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE password_recoveries(
            delivery uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            store_id uuid NOT NULL,
            actor uuid NOT NULL,
            access_revision bigint NOT NULL,
            proof bytea UNIQUE CHECK(octet_length(proof)=32),
            issued_at timestamptz NOT NULL,
            expires_at timestamptz NOT NULL CHECK(expires_at=issued_at+interval '15 minutes'),
            closed_at timestamptz,
            reason text CHECK(reason IN ('consumed','expired','replaced','delivery_failed',
                'restored','membership_changed','suspended','transfer')),
            FOREIGN KEY(store_id,actor) REFERENCES members(store_id,actor),
            CHECK((proof IS NULL)=(closed_at IS NOT NULL)),
            CHECK((proof IS NULL)=(reason IS NOT NULL))
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX recovery_pending ON password_recoveries(store_id,actor)
        WHERE proof IS NOT NULL
    """)
    op.execute("""
        CREATE INDEX recovery_recent ON password_recoveries(store_id,actor,issued_at DESC)
    """)
    op.execute("ALTER TABLE password_recoveries ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE password_recoveries FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY recovery_per_store ON password_recoveries TO grade_schema
        USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
    """)
    request_code()
    reset_password()
    invalidate()


def request_code() -> None:
    op.execute("""
        CREATE FUNCTION issue_recovery(expected text,mailbox text,fingerprint bytea)
        RETURNS TABLE(delivery uuid,recipient text)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            shop uuid:=nullif(current_setting('app.store_id',true),'')::uuid;
            person uuid;
            version bigint;
            destination text;
            issued timestamptz;
        BEGIN
            IF shop IS NULL OR public.resolve_active_host(expected) IS DISTINCT FROM shop
              OR expected !~ '^[a-z0-9-]+[.]localhost$' OR right(mailbox,5)<>'.test'
              OR fingerprint IS NULL OR octet_length(fingerprint)<>32 THEN RETURN; END IF;

            -- Never use the submitted destination for delivery. Require an accepted invitation
            -- to the current address. Seeded logins and changed, unverified contacts are excluded.
            SELECT m.actor,m.access_revision,m.email INTO person,version,destination
            FROM public.members m
            WHERE m.store_id=shop AND m.active AND m.email=mailbox AND (
                EXISTS (SELECT FROM public.team_invites t
                    WHERE t.store_id=shop AND t.member_id=m.actor AND t.reason='accepted'
                      AND t.recipient=m.email)
                OR EXISTS (SELECT FROM public.owner_invites i
                    JOIN public.seller_reviews r USING(store_id)
                    JOIN public.seller_applications a USING(protocol)
                    WHERE i.store_id=shop AND i.actor=m.actor AND i.reason='accepted'
                      AND lower(a.contact)=m.email AND r.verdict='approved')
            ) FOR UPDATE OF m;
            IF NOT FOUND THEN RETURN; END IF;
            issued:=clock_timestamp();
            IF EXISTS(SELECT FROM public.password_recoveries WHERE store_id=shop AND actor=person
                      AND issued_at>issued-interval '1 minute')
                OR (SELECT count(*) FROM public.password_recoveries
                    WHERE store_id=shop AND actor=person
                    AND issued_at>issued-interval '15 minutes')>=3 THEN RETURN; END IF;
            UPDATE public.password_recoveries SET proof=NULL,closed_at=issued,
              reason=CASE WHEN expires_at<=issued THEN 'expired' ELSE 'replaced' END
            WHERE store_id=shop AND actor=person AND proof IS NOT NULL;
            RETURN QUERY INSERT INTO public.password_recoveries AS p
                (store_id,actor,access_revision,proof,issued_at,expires_at)
                VALUES(shop,person,version,fingerprint,issued,issued+interval '15 minutes')
                RETURNING p.delivery,destination;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION issue_recovery(text,text,bytea) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION fail_recovery(failed uuid) RETURNS void
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            UPDATE public.password_recoveries SET proof=NULL,closed_at=clock_timestamp(),
              reason='delivery_failed'
            WHERE delivery=failed AND proof IS NOT NULL
              AND store_id=nullif(current_setting('app.store_id',true),'')::uuid
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION fail_recovery(uuid) FROM PUBLIC")


def reset_password() -> None:
    op.execute("""
        CREATE FUNCTION recovery_candidate(expected text,fingerprint bytea)
        RETURNS boolean LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT EXISTS (
                SELECT FROM public.password_recoveries p
                JOIN public.store_hosts h USING(store_id)
                JOIN public.members m USING(store_id,actor)
                WHERE p.store_id=nullif(current_setting('app.store_id',true),'')::uuid
                  AND h.active AND h.host=expected AND p.proof=fingerprint
                  AND m.active AND m.access_revision=p.access_revision
                  AND p.expires_at>clock_timestamp()
            )
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION recovery_candidate(text,bytea) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION consume_recovery(expected text,fingerprint bytea,encoded text)
        RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            shop uuid:=nullif(current_setting('app.store_id',true),'')::uuid;
            person uuid;
            mailbox text;
            version bigint;
        BEGIN
            IF shop IS NULL OR public.resolve_active_host(expected) IS DISTINCT FROM shop
              OR encoded IS NULL OR length(encoded) NOT BETWEEN 56 AND 255
              OR NOT starts_with(encoded,'$argon2id$v=19$') THEN RETURN NULL; END IF;
            SELECT m.actor,m.email,m.access_revision INTO person,mailbox,version
            FROM public.members m JOIN public.password_recoveries p USING(store_id,actor)
            WHERE m.store_id=shop AND m.active AND m.access_revision=p.access_revision
              AND p.proof=fingerprint AND m.password_hash<>encoded
            FOR UPDATE OF m;
            IF NOT FOUND THEN RETURN NULL; END IF;
            UPDATE public.password_recoveries SET proof=NULL,reason='consumed',
                closed_at=clock_timestamp()
            WHERE store_id=shop AND actor=person AND access_revision=version
              AND proof=fingerprint AND expires_at>clock_timestamp();
            IF NOT FOUND THEN RETURN NULL; END IF;
            -- rotate_membership bumps the revision and revokes every session for this member.
            UPDATE public.members SET password_hash=encoded
            WHERE store_id=shop AND actor=person AND active AND access_revision=version;
            IF NOT FOUND THEN RAISE EXCEPTION 'Membership changed'; END IF;
            RETURN mailbox;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION consume_recovery(text,bytea,text) FROM PUBLIC")


def invalidate() -> None:
    op.execute("""
        CREATE FUNCTION invalidate_recoveries() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
            affected uuid;
            successor uuid;
        BEGIN
            IF TG_TABLE_NAME IN ('members','store_owners') THEN affected:=OLD.actor; END IF;
            IF TG_TABLE_NAME='store_owners' THEN successor:=NEW.actor; END IF;
            PERFORM set_config('app.store_id',OLD.store_id::text,true);
            UPDATE public.password_recoveries SET proof=NULL,closed_at=clock_timestamp(),
                reason=TG_ARGV[0]
            WHERE store_id=OLD.store_id AND proof IS NOT NULL
              AND (affected IS NULL OR actor=affected OR actor=successor);
            PERFORM set_config('app.store_id',previous_context,true);
            RETURN NULL;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION invalidate_recoveries() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER close_recovery_on_suspension AFTER UPDATE ON store_hosts
        FOR EACH ROW WHEN ((OLD.active AND NOT NEW.active) OR OLD.host<>NEW.host)
        EXECUTE FUNCTION invalidate_recoveries('suspended')
    """)
    op.execute("""
        CREATE TRIGGER close_recovery_on_revision AFTER UPDATE ON members
        FOR EACH ROW WHEN (OLD.access_revision<>NEW.access_revision)
        EXECUTE FUNCTION invalidate_recoveries('membership_changed')
    """)
    op.execute("""
        CREATE TRIGGER close_recovery_on_transfer AFTER UPDATE OF actor ON store_owners
        FOR EACH ROW WHEN (OLD.actor<>NEW.actor)
        EXECUTE FUNCTION invalidate_recoveries('transfer')
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve a troca de credencial e as revogações.")
