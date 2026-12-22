"""Private intake of store proposals. A protocol grants no access."""

from alembic import op

revision = "0005_sellers"
down_revision = "0004_membership"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE seller_applications(
            protocol uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            operation uuid UNIQUE NOT NULL,
            name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 80),
            address text NOT NULL CHECK (char_length(address) BETWEEN 5 AND 253),
            contact text NOT NULL CHECK (char_length(contact) BETWEEN 3 AND 254),
            submitted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            status text NOT NULL DEFAULT 'pending' CHECK (status='pending')
        )
    """)
    op.execute("""
        CREATE INDEX seller_rate ON seller_applications(lower(contact), submitted_at DESC)
    """)
    op.execute("ALTER TABLE seller_applications ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE seller_applications FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY intake ON seller_applications TO grade_schema
        USING (true) WITH CHECK (true)
    """)
    op.execute("""
        CREATE FUNCTION submit_seller(intent uuid, brand text, requested text, mailbox text)
        RETURNS TABLE(outcome text, receipt uuid)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            earlier public.seller_applications%ROWTYPE;
        BEGIN
            PERFORM pg_advisory_xact_lock(1701,hashtext(intent::text));
            SELECT * INTO earlier FROM public.seller_applications WHERE operation=intent;
            IF FOUND THEN
                IF (earlier.name,earlier.address,earlier.contact)=(brand,requested,mailbox) THEN
                    RETURN QUERY SELECT 'accepted'::text,earlier.protocol;
                ELSE
                    RETURN QUERY SELECT 'diverged'::text,NULL::uuid;
                END IF;
                RETURN;
            END IF;
            IF EXISTS (SELECT 1 FROM public.store_hosts WHERE host=requested) THEN
                RETURN QUERY SELECT 'occupied'::text,NULL::uuid;
                RETURN;
            END IF;
            PERFORM pg_advisory_xact_lock(1702,hashtext(lower(mailbox)));
            IF (SELECT count(*) FROM public.seller_applications
                WHERE lower(contact)=lower(mailbox)
                  AND submitted_at>clock_timestamp()-interval '15 minutes') >= 3 THEN
                RETURN QUERY SELECT 'limited'::text,NULL::uuid;
                RETURN;
            END IF;
            RETURN QUERY
                INSERT INTO public.seller_applications(operation,name,address,contact)
                VALUES(intent,brand,requested,mailbox) RETURNING 'accepted'::text,protocol;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION submit_seller(uuid,text,text,text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION submit_seller(uuid,text,text,text) TO grade_app")


def downgrade() -> None:
    raise RuntimeError("Preserve os protocolos. Reverta a aplicação.")
