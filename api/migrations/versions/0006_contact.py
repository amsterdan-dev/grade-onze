"""Prove control of an application contact without granting access to a store."""

from alembic import op

revision = "0006_contact"
down_revision = "0005_sellers"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE seller_codes(
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            protocol uuid NOT NULL REFERENCES seller_applications ON DELETE CASCADE,
            proof bytea CHECK(octet_length(proof)=32),
            issued_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            attempts smallint NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 5),
            verified_at timestamptz,
            CHECK(verified_at IS NULL OR proof IS NULL),
            CHECK(attempts < 5 OR proof IS NULL)
        )
    """)
    op.execute("CREATE INDEX recent_codes ON seller_codes(protocol,issued_at DESC)")
    op.execute("""
        CREATE UNIQUE INDEX one_live_code ON seller_codes(protocol)
        WHERE proof IS NOT NULL OR verified_at IS NOT NULL
    """)
    op.execute("ALTER TABLE seller_codes ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE seller_codes FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY codes ON seller_codes TO grade_schema USING (true) WITH CHECK (true)")
    op.execute("""
        CREATE FUNCTION reset_contact() RETURNS trigger LANGUAGE plpgsql
        SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            DELETE FROM public.seller_codes WHERE protocol=OLD.protocol;
            RETURN NEW;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION reset_contact() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER reset_verification BEFORE UPDATE ON seller_applications
        FOR EACH ROW WHEN (OLD.contact IS DISTINCT FROM NEW.contact
          OR OLD.address IS DISTINCT FROM NEW.address)
        EXECUTE FUNCTION reset_contact()
    """)
    op.execute("""
        CREATE FUNCTION issue_seller_code(requested uuid, zone text, fingerprint bytea)
        RETURNS TABLE(outcome text, recipient text)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            mailbox text;
            issued timestamptz;
        BEGIN
            SELECT contact INTO mailbox FROM public.seller_applications
              WHERE protocol=requested AND status='pending'
              AND substr(address,strpos(address,'.')+1)=zone FOR UPDATE;
            IF NOT FOUND OR fingerprint IS NULL THEN
                RETURN QUERY SELECT 'invalid'::text,NULL::text;
                RETURN;
            END IF;
            IF EXISTS(SELECT FROM public.seller_codes
                      WHERE protocol=requested AND verified_at IS NOT NULL) THEN
                RETURN QUERY SELECT 'verified'::text,NULL::text;
                RETURN;
            END IF;
            issued := clock_timestamp();
            IF EXISTS(SELECT FROM public.seller_codes WHERE protocol=requested
                      AND issued_at>issued-interval '1 minute')
               OR (SELECT count(*) FROM public.seller_codes WHERE protocol=requested
                   AND issued_at>issued-interval '15 minutes')>=3 THEN
                RETURN QUERY SELECT 'limited'::text,NULL::text;
                RETURN;
            END IF;
            UPDATE public.seller_codes SET proof=NULL
              WHERE protocol=requested AND proof IS NOT NULL;
            DELETE FROM public.seller_codes WHERE protocol=requested
              AND issued_at<=issued-interval '15 minutes';
            INSERT INTO public.seller_codes(protocol,proof,issued_at)
            VALUES(requested,fingerprint,issued);
            RETURN QUERY SELECT 'accepted'::text,mailbox;
        END $$
    """)
    op.execute("""
        CREATE FUNCTION confirm_seller_contact(requested uuid, zone text, fingerprint bytea)
        RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            matched boolean;
        BEGIN
            PERFORM 1 FROM public.seller_applications WHERE protocol=requested
              AND status='pending' AND substr(address,strpos(address,'.')+1)=zone FOR UPDATE;
            IF NOT FOUND THEN RETURN false; END IF;
            UPDATE public.seller_codes
            SET proof=CASE WHEN proof=fingerprint OR attempts>=4 THEN NULL ELSE proof END,
                attempts=attempts+1,
                verified_at=CASE WHEN proof=fingerprint THEN clock_timestamp() END
            WHERE protocol=requested AND proof IS NOT NULL
              AND issued_at>clock_timestamp()-interval '15 minutes'
            RETURNING verified_at IS NOT NULL INTO matched;
            RETURN coalesce(matched,false);
        END $$
    """)
    for function in ("issue_seller_code", "confirm_seller_contact"):
        signature = f"{function}(uuid,text,bytea)"
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO grade_app")


def downgrade() -> None:
    raise RuntimeError("Mantenha o histórico e desative a emissão antes de voltar a aplicação.")
