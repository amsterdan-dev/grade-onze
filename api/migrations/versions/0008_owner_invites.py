"""Revocable first-access invitations for confirmed, unclaimed stores."""

from alembic import op

revision = "0008_owner_invites"
down_revision = "0007_review"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE owner_invites(
            delivery uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            store_id uuid NOT NULL,
            actor uuid NOT NULL,
            access_revision bigint NOT NULL,
            proof bytea CHECK(octet_length(proof)=32),
            issued_at timestamptz NOT NULL,
            expires_at timestamptz NOT NULL,
            issued_by name NOT NULL DEFAULT session_user,
            closed_at timestamptz,
            closed_by name,
            reason text CHECK(reason IN
                ('operator','delivery_failed','replaced','expired','suspended',
                 'identity_changed','restored')),
            FOREIGN KEY(store_id,actor) REFERENCES members(store_id,actor),
            CHECK(expires_at=issued_at+interval '30 minutes'),
            CHECK((proof IS NULL)=(closed_at IS NOT NULL)),
            CHECK((proof IS NULL)=(closed_by IS NOT NULL)),
            CHECK((proof IS NULL)=(reason IS NOT NULL))
        )
    """)
    op.execute("CREATE INDEX invitations_recent ON owner_invites(store_id,issued_at DESC)")
    op.execute("""
        CREATE UNIQUE INDEX invitations_pending ON owner_invites(store_id) WHERE proof IS NOT NULL
    """)
    op.execute("ALTER TABLE owner_invites ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE owner_invites FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY invitation ON owner_invites TO grade_schema
        USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
    """)

    # The issuing operator confirms the host. The address for delivery is not an input.
    op.execute("""
        CREATE FUNCTION issue_owner_invite(requested uuid, expected text, fingerprint bytea)
        RETURNS TABLE(outcome text, delivery uuid, recipient text)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            shop uuid;
            mailbox text;
            member_id uuid;
            version bigint;
            issued timestamptz;
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
        BEGIN
            SELECT h.store_id,lower(a.contact) INTO shop,mailbox
            FROM public.seller_reviews r
            JOIN public.store_hosts h USING(store_id)
            JOIN public.seller_applications a USING(protocol)
            JOIN public.seller_codes c ON c.id=r.confirmation AND c.protocol=r.protocol
            WHERE r.protocol=requested AND r.verdict='approved' AND a.status='approved'
              AND c.verified_at IS NOT NULL AND h.active AND h.host=expected
              AND h.host=a.address AND h.host ~ '^[a-z0-9-]+[.]localhost$'
              AND right(lower(a.contact),5)='.test' AND octet_length(fingerprint)=32
            FOR UPDATE OF h;
            IF NOT FOUND THEN RETURN; END IF;

            PERFORM set_config('app.store_id',shop::text,true);
            SELECT m.actor,m.access_revision INTO member_id,version
            FROM public.store_owners o JOIN public.members m USING(store_id,actor)
            WHERE o.store_id=shop AND m.email=mailbox AND NOT m.active AND NOT m.can_edit
              AND m.password_hash='!pending' FOR SHARE OF o,m;
            IF NOT FOUND THEN
                PERFORM set_config('app.store_id',previous_context,true);
                RETURN;
            END IF;

            issued:=clock_timestamp();
            IF EXISTS (SELECT FROM public.owner_invites i WHERE i.store_id=shop
                       AND i.issued_at>issued-interval '1 minute')
               OR (SELECT count(*) FROM public.owner_invites i WHERE i.store_id=shop
                   AND i.issued_at>issued-interval '15 minutes')>=3 THEN
                PERFORM set_config('app.store_id',previous_context,true);
                RETURN QUERY SELECT 'limited'::text,NULL::uuid,NULL::text;
                RETURN;
            END IF;
            UPDATE public.owner_invites SET proof=NULL,closed_at=issued,closed_by=session_user,
                reason=CASE WHEN expires_at<=issued THEN 'expired' ELSE 'replaced' END
            WHERE store_id=shop AND proof IS NOT NULL;
            RETURN QUERY
                INSERT INTO public.owner_invites AS i
                    (store_id,actor,access_revision,proof,issued_at,expires_at)
                VALUES (shop,member_id,version,fingerprint,issued,issued+interval '30 minutes')
                RETURNING 'issued'::text,i.delivery,mailbox;
            PERFORM set_config('app.store_id',previous_context,true);
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION issue_owner_invite(uuid,text,bytea) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION revoke_owner_invite(requested uuid, expected text, failed_delivery uuid)
        RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            shop uuid;
            changed boolean;
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
        BEGIN
            SELECT h.store_id INTO shop FROM public.seller_reviews r
            JOIN public.store_hosts h USING(store_id)
            WHERE r.protocol=requested AND h.host=expected AND r.verdict='approved'
            FOR UPDATE OF h;
            IF NOT FOUND THEN RETURN false; END IF;
            PERFORM set_config('app.store_id',shop::text,true);
            UPDATE public.owner_invites SET proof=NULL,closed_at=clock_timestamp(),
                closed_by=session_user,
                reason=CASE WHEN failed_delivery IS NULL THEN 'operator' ELSE 'delivery_failed' END
            WHERE store_id=shop AND proof IS NOT NULL
              AND (failed_delivery IS NULL OR delivery=failed_delivery);
            changed:=FOUND;
            PERFORM set_config('app.store_id',previous_context,true);
            RETURN changed;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION revoke_owner_invite(uuid,text,uuid) FROM PUBLIC")

    op.execute("""
        CREATE FUNCTION invalidate_owner_invite() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
            affected uuid;
        BEGIN
            IF TG_TABLE_NAME='members' THEN affected:=OLD.actor; END IF;
            PERFORM set_config('app.store_id',OLD.store_id::text,true);
            UPDATE public.owner_invites SET proof=NULL,closed_at=clock_timestamp(),
                closed_by=session_user,reason=TG_ARGV[0]
            WHERE store_id=OLD.store_id AND proof IS NOT NULL
              AND (affected IS NULL OR actor=affected);
            PERFORM set_config('app.store_id',previous_context,true);
            RETURN NEW;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION invalidate_owner_invite() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER close_invite_on_suspension AFTER UPDATE ON store_hosts
        FOR EACH ROW WHEN ((OLD.active AND NOT NEW.active) OR OLD.host<>NEW.host)
        EXECUTE FUNCTION invalidate_owner_invite('suspended')
    """)
    op.execute("""
        CREATE TRIGGER close_invite_on_membership_change AFTER UPDATE ON members
        FOR EACH ROW WHEN (OLD.access_revision<>NEW.access_revision)
        EXECUTE FUNCTION invalidate_owner_invite('identity_changed')
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve o histórico de convites e as revogações.")
