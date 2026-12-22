"""A review binds the confirmed proposal, the host and its unclaimed owner."""

from alembic import op

revision = "0007_review"
down_revision = "0006_contact"


def upgrade() -> None:
    op.execute("""
        ALTER TABLE seller_applications DROP CONSTRAINT seller_applications_status_check,
            ADD CONSTRAINT application_state
            CHECK(status IN ('pending','approved','declined')) NOT VALID
    """)
    op.execute("""
        ALTER TABLE members ADD CONSTRAINT pending_owner_cannot_login
        CHECK(password_hash <> '!pending' OR NOT active) NOT VALID
    """)
    op.execute("""
        CREATE TABLE store_owners(
            store_id uuid PRIMARY KEY,
            actor uuid NOT NULL,
            FOREIGN KEY(store_id,actor) REFERENCES members(store_id,actor)
        )
    """)
    op.execute("ALTER TABLE store_owners ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE store_owners FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY ownership ON store_owners TO grade_schema
        USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
    """)
    op.execute("""
        CREATE TABLE seller_reviews(
            protocol uuid PRIMARY KEY REFERENCES seller_applications,
            confirmation bigint NOT NULL REFERENCES seller_codes,
            verdict text NOT NULL CHECK(verdict IN ('approved','declined')),
            evidence text NOT NULL CHECK(evidence ~ '^FIC-[0-9]{6}$'),
            reviewer name NOT NULL DEFAULT session_user,
            reviewed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            store_id uuid UNIQUE REFERENCES store_hosts,
            CHECK((verdict='approved')=(store_id IS NOT NULL))
        )
    """)
    op.execute("ALTER TABLE seller_reviews ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE seller_reviews FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY review ON seller_reviews TO grade_schema
        USING (true) WITH CHECK (true)
    """)
    # Simulator only. The production migration never grants access to either function.
    op.execute("""
        CREATE FUNCTION review_dossier(requested uuid)
        RETURNS TABLE(brand text,address text,confirmation bigint)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT a.name,a.address,c.id FROM public.seller_applications a
            JOIN public.seller_codes c USING(protocol)
            WHERE a.protocol=requested AND c.verified_at IS NOT NULL
              AND a.address ~ '^[a-z0-9-]+[.]localhost$' AND right(a.contact,5)='.test'
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION review_dossier(uuid) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION decide_application(
            requested uuid, brand text, expected text, proof bigint, document text, choice text
        ) RETURNS TABLE(outcome text, shop uuid)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            proposal public.seller_applications%ROWTYPE;
            prior public.seller_reviews%ROWTYPE;
            new_store uuid;
            owner_id uuid;
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
        BEGIN
            SELECT * INTO proposal FROM public.seller_applications
            WHERE protocol=requested FOR UPDATE;
            IF NOT FOUND OR proposal.name IS DISTINCT FROM brand
                OR proposal.address IS DISTINCT FROM expected OR NOT EXISTS (
                    SELECT FROM public.review_dossier(requested) d WHERE d.confirmation=proof
                ) OR choice IS NULL OR choice NOT IN ('approved','declined')
                  OR document IS NULL OR document !~ '^FIC-[0-9]{6}$' THEN
                RETURN QUERY SELECT 'stale'::text,NULL::uuid;
                RETURN;
            END IF;
            SELECT * INTO prior FROM public.seller_reviews WHERE protocol=requested;
            IF FOUND THEN
                IF (prior.verdict,prior.evidence,prior.confirmation)=(choice,document,proof) THEN
                    RETURN QUERY SELECT prior.verdict,prior.store_id;
                ELSE
                    RETURN QUERY SELECT 'stale'::text,NULL::uuid;
                END IF;
                RETURN;
            END IF;
            IF choice='approved' THEN
                INSERT INTO public.store_hosts(store_id,host,active)
                    VALUES (gen_random_uuid(),proposal.address,true)
                    ON CONFLICT (host) DO NOTHING RETURNING store_id INTO new_store;
                IF NOT FOUND THEN
                    RETURN QUERY SELECT 'taken'::text,NULL::uuid;
                    RETURN;
                END IF;
                PERFORM set_config('app.store_id',new_store::text,true);
                INSERT INTO public.stores(store_id,name) VALUES(new_store,proposal.name);
                owner_id:=gen_random_uuid();
                INSERT INTO public.members(store_id,actor,email,password_hash,active,can_edit)
                    VALUES(new_store,owner_id,lower(proposal.contact),'!pending',false,false);
                INSERT INTO public.store_owners(store_id,actor) VALUES(new_store,owner_id);
                PERFORM set_config('app.store_id',previous_context,true);
            END IF;
            INSERT INTO public.seller_reviews(protocol,confirmation,verdict,evidence,store_id)
                VALUES(requested,proof,choice,document,new_store);
            UPDATE public.seller_applications SET status=choice WHERE protocol=requested;
            RETURN QUERY SELECT choice,new_store;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION decide_application(uuid,text,text,bigint,text,text) FROM PUBLIC
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve as decisões e os vínculos. Reverta os serviços em conjunto.")
