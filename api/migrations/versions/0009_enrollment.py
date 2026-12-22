"""Consume a pending invitation and enable only read access, as one transaction."""

from alembic import op

revision = "0009_enrollment"
down_revision = "0008_owner_invites"


def upgrade() -> None:
    op.execute("""
        ALTER TABLE owner_invites DROP CONSTRAINT owner_invites_reason_check,
            ADD CONSTRAINT invitation_closure CHECK (reason IN
                ('operator','delivery_failed','replaced','expired','suspended',
                 'identity_changed','restored','accepted')) NOT VALID
    """)
    op.execute("""
        CREATE FUNCTION owner_candidate(expected text, fingerprint bytea)
        RETURNS boolean LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT EXISTS(
                SELECT FROM public.owner_invites i
                JOIN public.store_hosts h USING(store_id)
                JOIN public.store_owners o USING(store_id,actor)
                JOIN public.members m USING(store_id,actor)
                JOIN public.seller_reviews r USING(store_id)
                JOIN public.seller_applications a USING(protocol)
                WHERE h.store_id=nullif(current_setting('app.store_id',true),'')::uuid
                  AND h.active AND h.host=expected AND a.address=expected
                  AND r.verdict='approved' AND a.status='approved'
                  AND m.email=lower(a.contact) AND i.access_revision=m.access_revision
                  AND m.password_hash='!pending' AND NOT m.active AND NOT m.can_edit
                  AND i.proof=fingerprint AND i.expires_at>clock_timestamp()
            )
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION owner_candidate(text,bytea) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION enroll_owner(expected text, fingerprint bytea, encoded text)
        RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            shop uuid:=nullif(current_setting('app.store_id',true),'')::uuid;
            person uuid;
        BEGIN
            IF encoded IS NULL OR length(encoded) NOT BETWEEN 56 AND 255
              OR NOT starts_with(encoded,'$argon2id$v=19$') THEN RETURN false; END IF;

            -- Lock in the same order as issuance, suspension and membership changes.
            IF public.resolve_active_host(expected) IS DISTINCT FROM shop OR shop IS NULL
                THEN RETURN false; END IF;
            SELECT m.actor INTO person FROM public.members m
            JOIN public.store_owners o USING(store_id,actor)
            WHERE m.store_id=shop AND NOT m.active AND m.password_hash='!pending'
            FOR UPDATE OF m FOR SHARE OF o;
            IF NOT FOUND OR NOT public.owner_candidate(expected,fingerprint) THEN
                RETURN false;
            END IF;

            UPDATE public.owner_invites SET proof=NULL,reason='accepted',
                closed_by=session_user,closed_at=clock_timestamp()
            WHERE store_id=shop AND actor=person AND proof=fingerprint
              AND expires_at>clock_timestamp();
            IF NOT FOUND THEN RETURN false; END IF;
            UPDATE public.members SET password_hash=encoded,active=true
            WHERE store_id=shop AND actor=person AND NOT active AND NOT can_edit;
            IF NOT FOUND THEN RAISE EXCEPTION 'Pending owner changed'; END IF;
            RETURN true;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION enroll_owner(text,bytea,text) FROM PUBLIC")
    op.execute("""
        GRANT EXECUTE ON FUNCTION owner_candidate(text,bytea),
            enroll_owner(text,bytea,text) TO grade_app
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve as credenciais e o histórico de convites aceitos.")
