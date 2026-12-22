"""A separate, explicitly scoped central identity for local suspension rehearsals."""

from alembic import op

revision = "0015_moderation"
down_revision = "0014_panel_changes"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE moderators(
            actor uuid PRIMARY KEY,
            email text NOT NULL UNIQUE CHECK(right(email,5)='.test'),
            password_hash text NOT NULL CHECK(starts_with(password_hash,'$argon2id$v=19$')),
            active boolean NOT NULL DEFAULT true,
            generation bigint NOT NULL DEFAULT 1,
            credential bytea UNIQUE CHECK(octet_length(credential) BETWEEN 1 AND 1023),
            public_key bytea CHECK(octet_length(public_key) BETWEEN 1 AND 4096),
            counter bigint NOT NULL DEFAULT 0 CHECK(counter BETWEEN 0 AND 4294967295),
            CHECK((credential IS NULL)=(public_key IS NULL))
        )
    """)
    op.execute("""
        CREATE TABLE moderation_scope(
            actor uuid REFERENCES moderators,
            store_id uuid REFERENCES store_hosts,
            PRIMARY KEY(actor,store_id)
        )
    """)
    op.execute("""
        CREATE TABLE moderation_sessions(
            token text PRIMARY KEY CHECK(token ~ '^[a-f0-9]{64}$'),
            actor uuid NOT NULL REFERENCES moderators,
            generation bigint NOT NULL,
            csrf text NOT NULL,
            visible_versions jsonb NOT NULL DEFAULT '{}'::jsonb,
            expires_at timestamptz NOT NULL DEFAULT clock_timestamp()+interval '15 minutes'
        )
    """)
    op.execute("""
        CREATE TABLE moderation_trials(
            token text PRIMARY KEY REFERENCES moderation_sessions ON DELETE CASCADE,
            trial_id uuid UNIQUE NOT NULL,
            challenge bytea CHECK(octet_length(challenge) BETWEEN 32 AND 128),
            register boolean NOT NULL,
            store_id uuid REFERENCES store_hosts,
            host text,
            name text,
            revision bigint,
            reason text CHECK(reason IN ('commercial','security')),
            epoch bigint,
            expires_at timestamptz NOT NULL,
            taken_by xid8,
            CHECK((challenge IS NULL)=(taken_by IS NOT NULL)),
            CHECK(num_nonnulls(store_id,host,name,revision,reason,epoch) IN (0,6)),
            CHECK(NOT register OR store_id IS NULL)
        )
    """)
    op.execute("""
        CREATE TABLE moderation_receipts(
            id uuid PRIMARY KEY,
            actor uuid NOT NULL REFERENCES moderators,
            store_id uuid NOT NULL REFERENCES store_hosts,
            host text NOT NULL,
            name text NOT NULL,
            revision bigint NOT NULL,
            reason text NOT NULL CHECK(reason IN ('commercial','security')),
            recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
        )
    """)
    for table in ("moderators", "moderation_scope", "moderation_sessions", "moderation_trials"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY central ON {table} TO grade_schema USING (true) WITH CHECK (true)
        """)
    op.execute("ALTER TABLE moderation_receipts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE moderation_receipts FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant ON moderation_receipts TO grade_schema
        USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
    """)
    revocation()
    sessions()
    targets()
    trials()
    finish()


def revocation() -> None:
    op.execute("""
        CREATE FUNCTION rotate_moderation() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            NEW.generation:=OLD.generation+1;
            DELETE FROM public.moderation_sessions WHERE actor=OLD.actor;
            RETURN NEW;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION rotate_moderation() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER rotate_moderation BEFORE UPDATE OF email,password_hash,active,generation
        ON moderators FOR EACH ROW EXECUTE FUNCTION rotate_moderation()
    """)
    op.execute("""
        CREATE FUNCTION revoke_moderation_scope() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            UPDATE public.moderators SET generation=generation+1 WHERE actor=OLD.actor;
            RETURN NULL;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION revoke_moderation_scope() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER revoke_moderation_scope AFTER DELETE OR UPDATE ON moderation_scope
        FOR EACH ROW EXECUTE FUNCTION revoke_moderation_scope()
    """)
    # A suspension followed by reopening invalidates even a decision with the same name.
    op.execute("ALTER TABLE store_hosts ADD COLUMN moderation_epoch bigint NOT NULL DEFAULT 1")
    op.execute("""
        CREATE FUNCTION rotate_host_epoch() RETURNS trigger
        LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            NEW.moderation_epoch:=OLD.moderation_epoch+1;
            RETURN NEW;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION rotate_host_epoch() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER rotate_host_epoch BEFORE UPDATE OF active,host ON store_hosts
        FOR EACH ROW WHEN (OLD.active<>NEW.active OR OLD.host<>NEW.host)
        EXECUTE FUNCTION rotate_host_epoch()
    """)


def sessions() -> None:
    op.execute("""
        CREATE FUNCTION moderation_candidate(mailbox text)
        RETURNS TABLE(actor uuid,password_hash text)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT m.actor,m.password_hash FROM public.moderators m
            WHERE m.email=mailbox AND m.active FOR SHARE
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION moderation_candidate(text) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION start_moderation(person uuid,sid text,proof text) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            DELETE FROM public.moderation_sessions
            WHERE actor=person AND expires_at<=clock_timestamp();
            INSERT INTO public.moderation_sessions(token,actor,generation,csrf)
            SELECT sid,m.actor,m.generation,proof FROM public.moderators m
            WHERE m.actor=person AND m.active FOR SHARE;
            RETURN FOUND;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION start_moderation(uuid,text,text) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION end_moderation(sid text) RETURNS void
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            DELETE FROM public.moderation_sessions WHERE token=sid
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION end_moderation(text) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION moderation_operator(sid text)
        RETURNS TABLE(actor uuid,email text,generation bigint,credential bytea,
                      public_key bytea,counter bigint,csrf text)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            -- Credential changes serialize all sessions for the same operator.
            PERFORM FROM public.moderators m JOIN public.moderation_sessions s USING(actor)
            WHERE s.token=sid AND m.active AND m.generation=s.generation FOR UPDATE OF m;
            IF NOT FOUND THEN RETURN; END IF;
            RETURN QUERY
            SELECT m.actor,m.email,m.generation,m.credential,m.public_key,m.counter,s.csrf
            FROM public.moderators m JOIN public.moderation_sessions s USING(actor)
            WHERE s.token=sid AND m.active AND m.generation=s.generation
              AND s.expires_at>clock_timestamp() FOR UPDATE OF s;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION moderation_operator(text) FROM PUBLIC")


def targets() -> None:
    op.execute("""
        CREATE FUNCTION moderation_target(person uuid,shop uuid,expected text,
            label text,version bigint) RETURNS bigint
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
            epoch bigint;
            matches boolean;
        BEGIN
            -- Take the same exclusive host lock as 0014 before any tenant data.
            SELECT h.moderation_epoch INTO epoch FROM public.store_hosts h
            JOIN public.moderation_scope a USING(store_id)
            WHERE a.actor=person AND h.store_id=shop AND h.active AND h.host=expected
              AND h.host ~ '^[a-z0-9-]+[.]localhost$' FOR UPDATE OF h;
            IF NOT FOUND THEN RETURN NULL; END IF;
            PERFORM set_config('app.store_id',shop::text,true);
            PERFORM FROM public.stores s WHERE s.store_id=shop AND s.name=label
              AND s.revision=version FOR SHARE;
            matches:=FOUND;
            PERFORM set_config('app.store_id',previous_context,true);
            IF matches THEN RETURN epoch; END IF;
            RETURN NULL;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION moderation_target(uuid,uuid,text,text,bigint) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION moderation_snapshot(person uuid) RETURNS TABLE(listed jsonb,versions jsonb)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
            item record;
            profile record;
        BEGIN
            listed:='[]'::jsonb;
            versions:='{}'::jsonb;
            -- Use the very same host and profile rows for display and authorization.
            FOR item IN SELECT h.store_id,h.host,h.moderation_epoch FROM public.store_hosts h
                JOIN public.moderation_scope a USING(store_id)
                WHERE a.actor=person AND h.active AND h.host ~ '^[a-z0-9-]+[.]localhost$'
                ORDER BY h.store_id
            LOOP
                PERFORM set_config('app.store_id',item.store_id::text,true);
                SELECT s.name,s.revision INTO profile
                FROM public.stores s WHERE s.store_id=item.store_id;
                IF NOT FOUND THEN CONTINUE; END IF;
                listed:=listed || jsonb_build_object('id',item.store_id,'host',item.host,
                    'name',profile.name,'revision',profile.revision);
                versions:=versions || jsonb_build_object(item.store_id::text,
                    jsonb_build_object('epoch',item.moderation_epoch,'revision',profile.revision));
            END LOOP;
            PERFORM set_config('app.store_id',previous_context,true);
            RETURN NEXT;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION moderation_snapshot(uuid) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION moderation_queue(person uuid) RETURNS jsonb
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT listed FROM public.moderation_snapshot(person)
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION moderation_queue(uuid) FROM PUBLIC")


def trials() -> None:
    op.execute("""
        CREATE FUNCTION issue_moderation(sid text,person uuid,authority bigint,trial uuid,
            nonce bytea,enroll boolean,shop uuid,expected text,label text,version bigint,
            cause text) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            current_epoch bigint;
        BEGIN
            PERFORM FROM public.moderation_operator(sid) m
            WHERE m.actor=person AND m.generation=authority AND (m.credential IS NULL)=enroll;
            IF NOT FOUND OR nonce IS NULL OR octet_length(nonce) NOT BETWEEN 32 AND 128
              OR num_nonnulls(shop,expected,label,version,cause) NOT IN (0,5)
              THEN RETURN false; END IF;
            IF shop IS NOT NULL THEN
                IF enroll OR cause NOT IN ('commercial','security') THEN RETURN false; END IF;
                current_epoch:=public.moderation_target(person,shop,expected,label,version);
                IF current_epoch IS NULL OR NOT EXISTS (
                    SELECT FROM public.moderation_sessions s
                    WHERE s.token=sid AND s.actor=person AND s.generation=authority
                      AND s.expires_at>clock_timestamp()
                      AND s.visible_versions->(shop::text)=jsonb_build_object(
                          'epoch',current_epoch,'revision',version)
                ) THEN RETURN false; END IF;
            END IF;
            INSERT INTO public.moderation_trials(token,trial_id,challenge,register,store_id,
                host,name,revision,reason,epoch,expires_at)
            VALUES(sid,trial,nonce,enroll,shop,expected,label,version,cause,
                current_epoch,clock_timestamp()+interval '2 minutes')
            ON CONFLICT(token) DO UPDATE SET trial_id=excluded.trial_id,
                challenge=excluded.challenge,register=excluded.register,store_id=excluded.store_id,
                host=excluded.host,name=excluded.name,revision=excluded.revision,
                reason=excluded.reason,epoch=excluded.epoch,expires_at=excluded.expires_at,
                taken_by=NULL;
            RETURN true;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION issue_moderation(
            text,uuid,bigint,uuid,bytea,boolean,uuid,text,text,bigint,text
        ) FROM PUBLIC
    """)
    op.execute("""
        CREATE FUNCTION take_moderation(sid text,person uuid,authority bigint,trial uuid)
        RETURNS TABLE(challenge bytea,register boolean)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM FROM public.moderation_operator(sid) m
            WHERE m.actor=person AND m.generation=authority;
            IF NOT FOUND THEN RETURN; END IF;
            RETURN QUERY UPDATE public.moderation_trials t
            SET challenge=NULL,taken_by=pg_current_xact_id()
            WHERE t.token=sid AND t.trial_id=trial AND t.challenge IS NOT NULL
              AND t.expires_at>clock_timestamp()
            RETURNING OLD.challenge,OLD.register;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION take_moderation(text,uuid,bigint,uuid) FROM PUBLIC")


def finish() -> None:
    op.execute("""
        CREATE FUNCTION finish_moderation(sid text,person uuid,authority bigint,trial uuid,
            identifier bytea,material bytea,prior bigint,observed bigint,
            shop uuid,expected text,label text,version bigint,cause text) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            decision public.moderation_trials%ROWTYPE;
            previous_context text:=coalesce(current_setting('app.store_id',true),'');
            snapshot record;
        BEGIN
            PERFORM FROM public.moderation_operator(sid) m
            WHERE m.actor=person AND m.generation=authority;
            IF NOT FOUND THEN RETURN NULL; END IF;
            DELETE FROM public.moderation_trials t
            WHERE t.token=sid AND t.trial_id=trial AND t.taken_by=pg_current_xact_id()
              AND t.expires_at>clock_timestamp() RETURNING * INTO decision;
            IF NOT FOUND OR (decision.store_id,decision.host,decision.name,
                decision.revision,decision.reason) IS DISTINCT FROM
                (shop,expected,label,version,cause) THEN RETURN NULL; END IF;
            IF observed IS NULL OR observed NOT BETWEEN 0 AND 4294967295
              OR identifier IS NULL OR octet_length(identifier) NOT BETWEEN 1 AND 1023
              THEN RETURN NULL; END IF;
            IF decision.register THEN
                IF prior IS NOT NULL OR material IS NULL
                  OR octet_length(material) NOT BETWEEN 1 AND 4096 THEN RETURN NULL; END IF;
                UPDATE public.moderators SET credential=identifier,public_key=material,
                    counter=observed WHERE actor=person AND credential IS NULL;
                IF NOT FOUND THEN RETURN NULL; END IF;
                RETURN '[]'::jsonb;
            END IF;
            IF shop IS NOT NULL THEN
                IF public.moderation_target(person,shop,expected,label,version)
                    IS DISTINCT FROM decision.epoch THEN RETURN NULL; END IF;
                IF decision.expires_at<=clock_timestamp() OR NOT EXISTS (
                    SELECT FROM public.moderation_sessions
                    WHERE token=sid AND expires_at>clock_timestamp()
                ) THEN RETURN NULL; END IF;
            END IF;
            UPDATE public.moderators SET counter=observed
            WHERE actor=person AND credential=identifier AND material IS NULL
              AND counter=prior AND (observed>prior OR (prior=0 AND observed=0));
            IF NOT FOUND THEN RETURN NULL; END IF;
            IF shop IS NOT NULL THEN
                PERFORM set_config('app.store_id',shop::text,true);
                INSERT INTO public.moderation_receipts(id,actor,store_id,host,name,revision,reason)
                VALUES(trial,person,shop,expected,label,version,cause)
                ON CONFLICT(id) DO NOTHING;
                IF FOUND THEN
                    UPDATE public.store_hosts SET active=false,suspension_reason=cause
                    WHERE store_id=shop AND active AND host=expected;
                    IF NOT FOUND THEN RAISE EXCEPTION 'Store changed'; END IF;
                ELSE
                    PERFORM set_config('app.store_id',previous_context,true);
                    RETURN NULL;
                END IF;
                PERFORM set_config('app.store_id',previous_context,true);
                UPDATE public.moderation_sessions SET visible_versions='{}'::jsonb WHERE token=sid;
                RETURN public.moderation_queue(person);
            END IF;
            SELECT * INTO snapshot FROM public.moderation_snapshot(person);
            UPDATE public.moderation_sessions SET visible_versions=snapshot.versions
            WHERE token=sid;
            RETURN snapshot.listed;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION finish_moderation(
            text,uuid,bigint,uuid,bytea,bytea,bigint,bigint,uuid,text,text,bigint,text
        ) FROM PUBLIC
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve suspensões, recibos e revogações da central.")
