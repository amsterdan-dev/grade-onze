"""One WebAuthn ceremony per store session, with local-only application grants."""

from alembic import op

revision = "0013_team_passkeys"
down_revision = "0012_password_reset"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE team_passkeys (
            store_id uuid NOT NULL,
            actor uuid NOT NULL,
            host text NOT NULL,
            credential bytea NOT NULL CHECK(octet_length(credential) BETWEEN 1 AND 1023),
            public_key bytea NOT NULL CHECK(octet_length(public_key) BETWEEN 1 AND 4096),
            counter bigint NOT NULL CHECK(counter BETWEEN 0 AND 4294967295),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY(store_id,actor),
            UNIQUE(store_id,credential),
            FOREIGN KEY(store_id,actor) REFERENCES members(store_id,actor)
        )
    """)
    op.execute("""
        CREATE TABLE team_key_trials (
            store_id uuid NOT NULL,
            token text NOT NULL,
            trial_id uuid NOT NULL UNIQUE,
            actor uuid NOT NULL,
            generation bigint NOT NULL,
            access_revision bigint NOT NULL,
            host text NOT NULL,
            challenge bytea CHECK(octet_length(challenge) BETWEEN 32 AND 128),
            register boolean NOT NULL,
            issued_at timestamptz NOT NULL,
            expires_at timestamptz NOT NULL,
            taken_by xid8,
            PRIMARY KEY(store_id,token),
            FOREIGN KEY(store_id,token) REFERENCES sessions(store_id,token) ON DELETE CASCADE,
            FOREIGN KEY(store_id,actor) REFERENCES members(store_id,actor),
            CHECK((challenge IS NULL)=(taken_by IS NOT NULL)),
            CHECK(expires_at<=issued_at+interval '120 seconds')
        )
    """)
    for table in ("team_passkeys", "team_key_trials"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY tenant ON {table} TO grade_schema
            USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
            WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        """)
    principal()
    challenge()
    finish()


def principal() -> None:
    op.execute("""
        CREATE FUNCTION team_key_principal(expected text,sid text)
        RETURNS TABLE(shop uuid,person uuid,authority bigint,revision bigint,mailbox text)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            shop:=nullif(current_setting('app.store_id',true),'')::uuid;
            IF shop IS NULL OR expected !~ '^[a-z0-9-]+[.]localhost$'
                OR public.resolve_active_host(expected) IS DISTINCT FROM shop THEN RETURN; END IF;
            -- Member rotation deletes sessions. Acquire the member lock before the session.
            SELECT o.actor,o.generation,m.access_revision,m.email
            INTO person,authority,revision,mailbox
            FROM public.store_owners o JOIN public.members m USING(store_id,actor)
            JOIN public.sessions s USING(store_id,actor)
            WHERE o.store_id=shop AND m.active AND right(m.email,5)='.test' AND s.token=sid
            FOR UPDATE OF o FOR SHARE OF m;
            IF NOT FOUND THEN RETURN; END IF;
            PERFORM FROM public.sessions s
            WHERE s.store_id=shop AND s.token=sid AND s.actor=person
                AND s.started>clock_timestamp()-interval '8 hours'
                AND s.last_seen>clock_timestamp()-interval '30 minutes'
            FOR UPDATE;
            IF FOUND THEN RETURN NEXT; END IF;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION team_key_principal(text,text) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION team_key_owner(expected text,sid text)
        RETURNS TABLE(actor uuid,email text,generation bigint,
                      credential bytea,public_key bytea,counter bigint)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT p.person,p.mailbox,p.authority,k.credential,k.public_key,k.counter
            FROM public.team_key_principal(expected,sid) p
            LEFT JOIN public.team_passkeys k ON k.store_id=p.shop AND k.actor=p.person
            WHERE k.host IS NULL OR k.host=expected
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION team_key_owner(text,text) FROM PUBLIC")


def challenge() -> None:
    op.execute("""
        CREATE FUNCTION issue_team_key_trial(expected text,sid text,principal uuid,
           epoch bigint,trial uuid,nonce bytea,enroll boolean) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            p record;
            issued timestamptz;
        BEGIN
            SELECT * INTO p FROM public.team_key_principal(expected,sid)
            WHERE person=principal AND authority=epoch;
            IF NOT FOUND OR enroll IS DISTINCT FROM (NOT EXISTS(
                SELECT FROM public.team_passkeys k WHERE k.store_id=p.shop AND k.actor=p.person
            )) THEN RETURN false; END IF;
            issued:=clock_timestamp();
            INSERT INTO public.team_key_trials
                (store_id,token,trial_id,actor,generation,access_revision,host,
                 challenge,register,issued_at,expires_at)
            VALUES(p.shop,sid,trial,p.person,p.authority,p.revision,expected,nonce,
                   enroll,issued,issued+interval '120 seconds')
            ON CONFLICT(store_id,token) DO UPDATE SET
                trial_id=excluded.trial_id,actor=excluded.actor,generation=excluded.generation,
                access_revision=excluded.access_revision,host=excluded.host,
                challenge=excluded.challenge,register=excluded.register,taken_by=NULL,
                issued_at=excluded.issued_at,expires_at=excluded.expires_at;
            RETURN true;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION issue_team_key_trial(text,text,uuid,bigint,uuid,bytea,boolean)
        FROM PUBLIC
    """)
    op.execute("""
        CREATE FUNCTION take_team_key_trial(expected text,sid text,principal uuid,
            epoch bigint,trial uuid) RETURNS TABLE(challenge bytea,register boolean)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            p record;
        BEGIN
            SELECT * INTO p FROM public.team_key_principal(expected,sid)
            WHERE person=principal AND authority=epoch;
            IF NOT FOUND THEN RETURN; END IF;
            -- Only this transaction may finish the consumed challenge.
            RETURN QUERY
            UPDATE public.team_key_trials t SET challenge=NULL,taken_by=pg_current_xact_id()
            WHERE t.store_id=p.shop AND t.actor=p.person AND t.token=sid AND t.host=expected
              AND t.trial_id=trial AND t.generation=p.authority AND t.access_revision=p.revision
              AND t.challenge IS NOT NULL AND t.expires_at>clock_timestamp()
            RETURNING OLD.challenge,OLD.register;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION take_team_key_trial(text,text,uuid,bigint,uuid) FROM PUBLIC
    """)


def finish() -> None:
    op.execute("""
        CREATE FUNCTION finish_team_key_trial(expected text,sid text,principal uuid,
            epoch bigint,trial uuid,identifier bytea,material bytea,prior bigint,observed bigint)
        RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            p record;
            enroll boolean;
        BEGIN
            SELECT * INTO p FROM public.team_key_principal(expected,sid)
            WHERE person=principal AND authority=epoch;
            IF NOT FOUND THEN RETURN NULL; END IF;
            DELETE FROM public.team_key_trials t
            WHERE t.store_id=p.shop AND t.actor=p.person AND t.token=sid AND t.host=expected
              AND t.trial_id=trial AND t.generation=p.authority AND t.access_revision=p.revision
              AND t.taken_by=pg_current_xact_id() AND t.expires_at>clock_timestamp()
            RETURNING t.register INTO enroll;
            IF NOT FOUND THEN RETURN NULL; END IF;
            IF enroll THEN
                IF material IS NULL OR prior IS NOT NULL THEN RETURN NULL; END IF;
                INSERT INTO public.team_passkeys(store_id,actor,host,credential,public_key,counter)
                VALUES(p.shop,p.person,expected,identifier,material,observed)
                ON CONFLICT DO NOTHING;
                IF NOT FOUND THEN RETURN NULL; END IF;
                RETURN '[]'::jsonb;
            END IF;
            UPDATE public.team_passkeys k SET counter=observed
            WHERE material IS NULL AND k.store_id=p.shop AND k.actor=p.person
              AND k.host=expected AND k.credential=identifier AND k.counter=prior
              AND (observed>prior OR (observed=0 AND prior=0));
            IF NOT FOUND THEN RETURN NULL; END IF;
            RETURN (
                SELECT coalesce(jsonb_agg(jsonb_build_object(
                    'email',m.email,'role',CASE WHEN m.can_edit THEN 'editor' ELSE 'viewer' END
                ) ORDER BY m.email),'[]'::jsonb)
                FROM public.members m
                WHERE m.store_id=p.shop AND m.active AND m.actor<>p.person
            );
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION finish_team_key_trial(
            text,text,uuid,bigint,uuid,bytea,bytea,bigint,bigint
        ) FROM PUBLIC
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve as chaves cadastradas e os contadores de autenticação.")
