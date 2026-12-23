"""Account-bound invitations, accepted revisions and auditable campaign changes."""

from alembic import op

revision = "0024_campaigns"
down_revision = "0023_stock"


def upgrade() -> None:
    tables()
    access()
    directory()
    commands()
    detail()


def tables() -> None:
    op.execute("""
        CREATE TABLE campaigns(
            store_id uuid NOT NULL,id uuid NOT NULL,captain uuid NOT NULL,
            phase text NOT NULL DEFAULT 'draft'
                CHECK(phase IN ('draft','open','review','refunding','cancelled')),
            exclusive_numbers boolean NOT NULL,closes_at timestamptz NOT NULL,
            revision bigint NOT NULL DEFAULT 1 CHECK(revision>0),
            grid_revision bigint NOT NULL DEFAULT 0 CHECK(grid_revision>=0),
            rules jsonb NOT NULL, accepted_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY(store_id,id),
            FOREIGN KEY(store_id,captain) REFERENCES members(store_id,actor)
        )
    """)
    op.execute("""
        CREATE TABLE campaign_proposals(
            store_id uuid,campaign_id uuid,revision bigint,
            rules jsonb NOT NULL,closes_at timestamptz NOT NULL,
            publisher uuid NOT NULL,created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY(store_id,campaign_id,revision),
            FOREIGN KEY(store_id,campaign_id) REFERENCES campaigns(store_id,id),
            FOREIGN KEY(store_id,publisher) REFERENCES members(store_id,actor)
        )
    """)
    op.execute("""
        CREATE TABLE campaign_members(
            store_id uuid,campaign_id uuid,id uuid DEFAULT gen_random_uuid(),
            actor uuid NOT NULL,revision bigint NOT NULL DEFAULT 0 CHECK(revision>=0),
            choices jsonb NOT NULL DEFAULT '{}'::jsonb,
            joined_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY(store_id,campaign_id,id), UNIQUE(store_id,campaign_id,actor),
            FOREIGN KEY(store_id,campaign_id) REFERENCES campaigns(store_id,id),
            FOREIGN KEY(store_id,actor) REFERENCES members(store_id,actor)
        )
    """)
    op.execute("""
        CREATE TABLE campaign_invitations(
            store_id uuid,campaign_id uuid,id uuid DEFAULT gen_random_uuid(),
            recipient uuid NOT NULL,invited_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            answer text CHECK(answer IN ('joined','revoked')),
            PRIMARY KEY(store_id,campaign_id,id),
            FOREIGN KEY(store_id,campaign_id) REFERENCES campaigns(store_id,id),
            FOREIGN KEY(store_id,recipient) REFERENCES members(store_id,actor)
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX invitation_waiting ON campaign_invitations(
            store_id,campaign_id,recipient
        ) WHERE answer IS NULL
    """)
    op.execute("""
        CREATE TABLE campaign_commands(
            store_id uuid,actor uuid,operation uuid,campaign_id uuid NOT NULL,
            action text NOT NULL,digest text NOT NULL,
            happened_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY(store_id,actor,operation),
            FOREIGN KEY(store_id,campaign_id) REFERENCES campaigns(store_id,id),
            FOREIGN KEY(store_id,actor) REFERENCES members(store_id,actor)
        )
    """)
    op.execute("""
        CREATE INDEX campaign_activity ON campaign_commands(store_id,campaign_id,happened_at)
    """)
    for table in (
        "campaigns",
        "campaign_members",
        "campaign_proposals",
        "campaign_invitations",
        "campaign_commands",
    ):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY in_store ON {table} TO grade_schema
            USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
            WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
        """)


def access() -> None:
    op.execute("""
        CREATE FUNCTION require_campaign_actor(shop uuid) RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid;
        BEGIN
            SELECT m.actor INTO person FROM public.members m JOIN public.sessions s
                USING(store_id,actor) JOIN public.store_hosts h USING(store_id)
            WHERE m.store_id=shop AND h.active AND m.active AND right(m.email,5)='.test'
                AND h.host IN ('aurora.localhost','mare.localhost')
                AND s.token=current_setting('app.purchase_session',true)
                AND s.started>clock_timestamp()-interval '8 hours'
                AND s.last_seen>clock_timestamp()-interval '30 minutes'
            FOR SHARE OF h,s;
            IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
            RETURN person;
        END $$
    """)
    op.execute("""
        CREATE FUNCTION campaign_editor(shop uuid,person uuid) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM public.require_catalog_publisher(shop,person);
            RETURN true;
        EXCEPTION WHEN insufficient_privilege THEN RETURN false;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION require_campaign_actor(uuid) FROM PUBLIC")
    op.execute("REVOKE ALL ON FUNCTION campaign_editor(uuid,uuid) FROM PUBLIC")
    # The sales migration replaces these guards when the first sale can exist.
    for function in ("campaign_has_sale", "campaign_owes_pieces"):
        op.execute(f"""
            CREATE FUNCTION {function}(shop uuid,campaign uuid,member uuid)
            RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp
            AS $$ SELECT false $$
        """)
        op.execute(f"REVOKE ALL ON FUNCTION {function}(uuid,uuid,uuid) FROM PUBLIC")


def directory() -> None:
    op.execute("""
        CREATE FUNCTION campaign_directory(shop uuid) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid; editor boolean;
        BEGIN
            person:=public.require_campaign_actor(shop);
            editor:=public.campaign_editor(shop,person);
            RETURN jsonb_build_object('editor',editor,'items',COALESCE((
                SELECT jsonb_agg(jsonb_build_object('id',c.id,'team',c.rules->>'name',
                    'registration_id',m.id) ORDER BY c.created_at DESC,c.id)
                FROM public.campaigns c LEFT JOIN public.campaign_members m
                    ON c.store_id=m.store_id AND c.id=m.campaign_id AND m.actor=person
                WHERE c.store_id=shop AND (editor OR c.captain=person OR m.id IS NOT NULL
                    OR (c.phase='open' AND c.closes_at>clock_timestamp() AND EXISTS(
                        SELECT FROM public.campaign_invitations i WHERE i.store_id=shop
                            AND i.campaign_id=c.id AND i.recipient=person AND i.answer IS NULL
                    )))
            ),'[]'::jsonb));
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION campaign_directory(uuid) FROM PUBLIC")


def commands() -> None:
    op.execute("""
        CREATE FUNCTION campaign_prior(shop uuid,command uuid,fingerprint text) RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid; prior public.campaign_commands%ROWTYPE;
        BEGIN
            person:=public.require_campaign_actor(shop);
            -- Serialize only retries of the same command, including first proposal creation.
            PERFORM pg_advisory_xact_lock(hashtextextended(shop::text||person||command,0));
            SELECT * INTO prior FROM public.campaign_commands a
                WHERE a.store_id=shop AND a.actor=person AND a.operation=command;
            IF FOUND AND prior.digest IS DISTINCT FROM fingerprint THEN
                RAISE check_violation;
            END IF;
            RETURN prior.campaign_id;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION campaign_prior(uuid,uuid,text) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION campaign_record(shop uuid,campaign uuid,command uuid,
            fingerprint text,verb text) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid;
        BEGIN
            person:=public.require_campaign_actor(shop);
            IF NOT EXISTS(SELECT FROM public.campaign_members m WHERE m.store_id=shop
                    AND m.campaign_id=campaign AND m.actor=person) AND NOT EXISTS (
                SELECT FROM public.campaigns c WHERE c.store_id=shop AND c.id=campaign
                    AND c.captain=person
            ) THEN PERFORM public.require_catalog_publisher(shop,person); END IF;
            INSERT INTO public.campaign_commands(store_id,actor,operation,campaign_id,action,digest)
            VALUES(shop,person,command,campaign,verb,fingerprint);
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION campaign_record(uuid,uuid,uuid,text,text) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION campaign_offer(shop uuid,campaign uuid,expected bigint,
            address text,deadline timestamptz,offer jsonb) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid; leader uuid;
        BEGIN
            person:=public.require_campaign_actor(shop);
            PERFORM public.require_catalog_publisher(shop,person);
            SELECT m.actor INTO leader FROM public.members m JOIN public.demo_buyers b
                USING(store_id,actor) WHERE m.store_id=shop AND m.email=address
                AND m.active AND b.active AND right(m.email,5)='.test';
            IF NOT FOUND OR deadline<=clock_timestamp()
                OR deadline>clock_timestamp()+interval '365 days' THEN RAISE check_violation;
            END IF;
            IF expected=0 THEN
                INSERT INTO public.campaigns(store_id,id,captain,exclusive_numbers,closes_at,rules)
                VALUES(shop,campaign,leader,(offer->>'exclusive')::boolean,deadline,offer);
            ELSE
                UPDATE public.campaigns SET revision=revision+1,closes_at=deadline,rules=offer,
                    exclusive_numbers=(offer->>'exclusive')::boolean
                WHERE store_id=shop AND id=campaign AND phase='draft' AND captain=leader
                    AND revision=expected;
                IF NOT FOUND THEN RAISE check_violation; END IF;
            END IF;
            INSERT INTO public.campaign_proposals(
                store_id,campaign_id,revision,rules,closes_at,publisher
            ) VALUES(shop,campaign,expected+1,offer,deadline,person);
        END $$
    """)
    op.execute(
        "REVOKE ALL ON FUNCTION campaign_offer(uuid,uuid,bigint,text,timestamptz,jsonb) FROM PUBLIC"
    )
    op.execute("""
        CREATE FUNCTION campaign_enroll(shop uuid,campaign uuid,verb text,expected bigint,
            address text,invitation uuid) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid; target uuid; c public.campaigns%ROWTYPE;
        BEGIN
            person:=public.require_campaign_actor(shop);
            SELECT * INTO c FROM public.campaigns WHERE store_id=shop AND id=campaign
                FOR NO KEY UPDATE;
            IF NOT FOUND OR c.closes_at<=clock_timestamp() THEN RAISE check_violation; END IF;
            IF verb='accept' AND c.phase='draft' AND c.revision=expected AND c.captain=person THEN
                UPDATE public.campaigns SET phase='open',accepted_at=clock_timestamp()
                    WHERE store_id=shop AND id=campaign;
            ELSIF c.phase='open' AND verb='join' THEN
                UPDATE public.campaign_invitations SET answer='joined'
                WHERE store_id=shop AND campaign_id=campaign AND recipient=person
                    AND answer IS NULL AND (invitation IS NULL OR id=invitation);
                IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
            ELSIF c.phase='open' AND verb IN ('invite','revoke')
                AND (c.captain=person OR public.campaign_editor(shop,person)) THEN
                IF verb='revoke' THEN
                    UPDATE public.campaign_invitations SET answer='revoked'
                        WHERE store_id=shop AND campaign_id=campaign AND id=invitation
                            AND answer IS NULL;
                    IF NOT FOUND THEN RAISE check_violation; END IF;
                ELSE
                    SELECT m.actor INTO target FROM public.members m JOIN public.demo_buyers b
                        USING(store_id,actor) WHERE m.store_id=shop AND m.email=address
                        AND m.active AND b.active AND right(m.email,5)='.test';
                    IF NOT FOUND OR EXISTS(SELECT FROM public.campaign_members m
                        WHERE m.store_id=shop AND m.campaign_id=campaign AND m.actor=target)
                        THEN RAISE check_violation; END IF;
                    INSERT INTO public.campaign_invitations(store_id,campaign_id,recipient)
                    VALUES(shop,campaign,target);
                END IF;
                RETURN;
            ELSE RAISE check_violation;
            END IF;
            IF NOT public.authorize_demo_buyer(shop,person) THEN RAISE insufficient_privilege;
            END IF;
            INSERT INTO public.campaign_members(store_id,campaign_id,actor)
                VALUES(shop,campaign,person);
        END $$
    """)
    op.execute(
        "REVOKE ALL ON FUNCTION campaign_enroll(uuid,uuid,text,bigint,text,uuid) FROM PUBLIC"
    )
    op.execute("""
        CREATE FUNCTION campaign_choice(shop uuid,campaign uuid,member uuid,expected bigint,
            chosen jsonb) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid;
        BEGIN
            person:=public.require_campaign_actor(shop);
            PERFORM FROM public.campaigns c WHERE c.store_id=shop AND c.id=campaign
                AND c.phase='open' AND c.closes_at>clock_timestamp() FOR SHARE;
            IF NOT FOUND OR public.campaign_has_sale(shop,campaign,member)
                THEN RAISE check_violation; END IF;
            UPDATE public.campaign_members m SET choices=chosen,revision=m.revision+1
                WHERE store_id=shop AND campaign_id=campaign AND id=member
                    AND actor=person AND m.revision=expected;
            IF NOT FOUND THEN RAISE check_violation; END IF;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION campaign_choice(uuid,uuid,uuid,bigint,jsonb) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION campaign_advance(shop uuid,campaign uuid,next_phase text,changed boolean)
        RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid;
        BEGIN
            person:=public.require_campaign_actor(shop);
            IF next_phase IS NOT NULL THEN PERFORM public.require_catalog_publisher(shop,person);
            ELSIF NOT EXISTS(SELECT FROM public.campaign_members m
                WHERE m.store_id=shop AND m.campaign_id=campaign AND m.actor=person)
                THEN PERFORM public.require_catalog_publisher(shop,person);
            END IF;
            UPDATE public.campaigns c SET phase=coalesce(next_phase,c.phase),
                grid_revision=c.grid_revision+changed::int
            WHERE c.store_id=shop AND c.id=campaign AND (next_phase IS NULL
                OR (c.phase IN ('open','review') AND next_phase IN ('review','refunding'))
                OR (c.phase='refunding' AND next_phase='cancelled'));
            IF NOT FOUND THEN RAISE check_violation; END IF;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION campaign_advance(uuid,uuid,text,boolean) FROM PUBLIC")


def detail() -> None:
    op.execute("""
        CREATE FUNCTION campaign_detail(shop uuid,campaign uuid,mode text) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid; editor boolean; leader boolean; seat uuid; invited uuid;
            c public.campaigns%ROWTYPE;
        BEGIN
            person:=public.require_campaign_actor(shop);
            editor:=public.campaign_editor(shop,person);
            IF mode='write' THEN
                SELECT * INTO c FROM public.campaigns WHERE store_id=shop AND id=campaign
                    FOR NO KEY UPDATE;
            ELSIF mode='uniform' THEN
                SELECT * INTO c FROM public.campaigns WHERE store_id=shop AND id=campaign FOR SHARE;
            ELSE
                SELECT * INTO c FROM public.campaigns WHERE store_id=shop AND id=campaign;
            END IF;
            IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
            leader:=c.captain=person;
            SELECT m.id INTO seat FROM public.campaign_members m WHERE m.store_id=shop
                AND m.campaign_id=campaign AND m.actor=person;
            SELECT i.id INTO invited FROM public.campaign_invitations i
                WHERE i.store_id=shop AND i.campaign_id=campaign AND i.recipient=person
                    AND i.answer IS NULL AND c.phase='open' AND c.closes_at>clock_timestamp();
            IF NOT (leader OR editor) AND seat IS NULL AND invited IS NULL
                THEN RAISE insufficient_privilege;
            END IF;
            RETURN jsonb_build_object(
                'id',c.id,'phase',c.phase,'revision',c.revision,'grid_revision',c.grid_revision,
                'rules',c.rules,'closes_at',c.closes_at,'accepted_at',c.accepted_at,
                'clock',clock_timestamp(),'editor',editor,'captain',leader,
                'registration_id',seat,'invitation_id',invited,
                'members',COALESCE((
                    SELECT jsonb_agg(jsonb_build_object('id',m.id,'revision',m.revision,
                        'choice',CASE WHEN m.id=seat THEN m.choices ELSE m.choices-'name' END)
                        ORDER BY m.joined_at,m.id)
                    FROM public.campaign_members m WHERE m.store_id=shop AND m.campaign_id=campaign
                        AND (editor OR leader OR seat IS NOT NULL)
                ),'[]'::jsonb),
                'invitations',COALESCE((
                    SELECT jsonb_agg(jsonb_build_object('id',i.id,'sent_at',i.invited_at)
                        ORDER BY i.invited_at,i.id) FROM public.campaign_invitations i
                    WHERE i.store_id=shop AND i.campaign_id=campaign AND i.answer IS NULL
                        AND (leader OR editor)
                ),'[]'::jsonb),
                'history',COALESCE((
                    SELECT jsonb_agg(x) FROM (
                        SELECT a.action,a.happened_at FROM public.campaign_commands a
                        WHERE a.store_id=shop AND a.campaign_id=campaign AND
                            (a.actor=person OR a.action IN ('create','revise','accept','close'))
                        ORDER BY a.happened_at DESC,a.operation LIMIT 20
                    ) x
                ),'[]'::jsonb)
            );
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION campaign_detail(uuid,uuid,text) FROM PUBLIC")
