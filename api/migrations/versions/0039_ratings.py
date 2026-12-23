"""Opt-in store ratings. A private delivery score alone never enters moderation."""

from alembic import op

revision = "0039_ratings"
down_revision = "0038_reports"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE store_ratings(
            store_id uuid, order_id uuid, id uuid NOT NULL DEFAULT uuidv7() UNIQUE,
            stars smallint NOT NULL CHECK(stars BETWEEN 1 AND 5),
            status text NOT NULL DEFAULT 'pending',
            revision bigint NOT NULL DEFAULT 1 CHECK(revision>0), reason text,
            PRIMARY KEY(store_id,order_id),
            FOREIGN KEY(store_id,order_id) REFERENCES support_ratings,
            CHECK((status='pending' AND reason IS NULL) OR
                  (status='held' AND reason IS NOT NULL AND reason IN ('invalid','duplicate')) OR
                  (status='published' AND reason IS NOT NULL AND reason='verified'))
        )
    """)
    op.execute("CREATE UNIQUE INDEX score_list ON store_ratings(store_id,id)")
    op.execute("""
        CREATE TABLE rating_receipts(
            id uuid PRIMARY KEY, actor uuid NOT NULL REFERENCES moderators,
            store_id uuid NOT NULL REFERENCES store_hosts,
            rating uuid NOT NULL, revision bigint NOT NULL,
            decision jsonb NOT NULL, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            FOREIGN KEY(store_id,rating) REFERENCES store_ratings(store_id,id),
            UNIQUE(rating,revision)
        )
    """)
    op.execute(
        "ALTER TABLE moderation_sessions ADD COLUMN seen_ratings jsonb NOT NULL DEFAULT '{}'"
    )
    op.execute("""
        CREATE TABLE rating_scope(
            actor uuid REFERENCES moderators,store_id uuid REFERENCES store_hosts,
            PRIMARY KEY(actor,store_id)
        )
    """)
    op.execute("""
        CREATE TRIGGER rotate_rating_scope AFTER INSERT OR UPDATE OR DELETE ON rating_scope
        FOR EACH ROW EXECUTE FUNCTION rotate_listing_scope()
    """)
    op.execute("""
        CREATE TABLE rating_trials(
            token text PRIMARY KEY REFERENCES moderation_sessions ON DELETE CASCADE,
            trial_id uuid NOT NULL UNIQUE,
            challenge bytea CHECK(octet_length(challenge)=64),
            intent jsonb NOT NULL, expires_at timestamptz NOT NULL, taken_by xid8,
            CHECK((challenge IS NULL)=(taken_by IS NOT NULL))
        )
    """)
    for table in ("rating_scope", "rating_trials", "store_ratings", "rating_receipts"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        rule = (
            "true"
            if table in {"rating_trials", "rating_scope"}
            else "store_id=nullif(current_setting('app.store_id',true),'')::uuid"
        )
        verbs = ("SELECT", "INSERT") if table == "rating_receipts" else ("ALL",)
        for verb in verbs:
            op.execute(
                f"CREATE POLICY scope_{verb} ON {table} FOR {verb} TO grade_schema "
                + (f"WITH CHECK ({rule})" if verb == "INSERT" else f"USING ({rule})")
            )
    consent()
    public_scores()
    page()
    trials()
    decide()


def consent() -> None:
    # This runs in the same transaction as a buyer's new, delivered-order rating.
    # In particular a restore or a changed replay never opts in an old private score.
    op.execute("""
        CREATE FUNCTION submit_score() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            INSERT INTO public.store_ratings(store_id,order_id,stars)
              SELECT r.store_id,r.order_id,r.stars FROM public.support_ratings r
              WHERE r.store_id=NEW.store_id AND r.order_id=NEW.order_id;
            IF NOT FOUND THEN RAISE check_violation; END IF;
            RETURN NULL;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION submit_score() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER submit_score AFTER INSERT ON support_events FOR EACH ROW
        WHEN (NEW.action='rate' AND NEW.details->'share'='true'::jsonb)
        EXECUTE FUNCTION submit_score()
    """)


def public_scores() -> None:
    op.execute("""
        CREATE FUNCTION public_scores(hostname text)
        RETURNS TABLE(count_votes bigint,stars_total bigint)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE shop uuid; previous text:=coalesce(current_setting('app.store_id',true),'');
        BEGIN
            shop:=public.resolve_active_host(hostname);
            IF shop IS NULL THEN RETURN; END IF;
            PERFORM set_config('app.store_id',shop::text,true);
            RETURN QUERY SELECT count(*),coalesce(sum(r.stars),0) FROM public.store_ratings r
                         WHERE r.store_id=shop AND r.status='published';
            PERFORM set_config('app.store_id',previous,true);
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION public_scores(text) FROM PUBLIC")


def page() -> None:
    op.execute("""
        CREATE FUNCTION score_document(hostname text,s stores,r store_ratings) RETURNS jsonb
        LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
            SELECT jsonb_build_object('store',jsonb_build_object(
                'id',(s).store_id,'host',hostname,'name',(s).name,'revision',(s).revision),
                'id',(r).id,'stars',(r).stars,'revision',(r).revision,
                'status',(r).status,'reason',(r).reason)
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION score_document(text,stores,store_ratings) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION rating_page(sid text,person uuid,cursor_id uuid) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            previous text:=coalesce(current_setting('app.store_id',true),'');
            candidates jsonb:='[]'; shop record; rows jsonb; visible jsonb;
        BEGIN
            FOR shop IN
                SELECT h.store_id,h.host,h.moderation_epoch FROM public.store_hosts h
                JOIN public.rating_scope a USING(store_id)
                WHERE a.actor=person AND h.active ORDER BY h.store_id FOR SHARE OF h
            LOOP
                PERFORM set_config('app.store_id',shop.store_id::text,true);
                SELECT coalesce(jsonb_agg(entry),'[]') INTO rows FROM (
                    SELECT jsonb_build_object('epoch',shop.moderation_epoch,
                        'target',public.score_document(shop.host,s,r)) AS entry
                    FROM public.store_ratings r JOIN public.stores s USING(store_id)
                    WHERE r.store_id=shop.store_id AND (cursor_id IS NULL OR r.id>cursor_id)
                    ORDER BY r.id LIMIT 13
                ) local_rows;
                SELECT coalesce(jsonb_agg(entry ORDER BY entry#>>'{target,id}'),'[]')
                INTO candidates FROM (
                    SELECT entry FROM jsonb_array_elements(candidates||rows) entry
                    ORDER BY entry#>>'{target,id}' LIMIT 13
                ) top_rows;
            END LOOP;
            PERFORM set_config('app.store_id',previous,true);
            SELECT coalesce(jsonb_agg(entry->'target' ORDER BY pos),'[]'),
                   coalesce(jsonb_object_agg(entry#>>'{target,id}',entry),'{}')
            INTO rows,visible FROM jsonb_array_elements(candidates)
              WITH ORDINALITY AS listed(entry,pos) WHERE pos<=12;
            UPDATE public.moderation_sessions SET seen_ratings=visible WHERE token=sid;
            RETURN jsonb_build_object('items',rows,'next_after',
               CASE WHEN jsonb_array_length(candidates)>12 THEN rows->11->>'id' END);
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION rating_page(text,uuid,uuid) FROM PUBLIC")


def trials() -> None:
    op.execute("""
        CREATE FUNCTION rating_target(sid text,person uuid,choice jsonb) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            previous text:=coalesce(current_setting('app.store_id',true),'');
            shop uuid:=(choice#>>'{target,store,id}')::uuid;
            ref uuid:=(choice#>>'{target,id}')::uuid;
            venue record; current_row jsonb;
        BEGIN
            SELECT h.host,h.moderation_epoch INTO venue FROM public.store_hosts h
                JOIN public.rating_scope a USING(store_id)
                WHERE h.store_id=shop AND a.actor=person AND h.active FOR SHARE OF h;
            IF NOT FOUND THEN RETURN false; END IF;
            PERFORM set_config('app.store_id',shop::text,true);
            SELECT public.score_document(venue.host,s,r) INTO current_row
            FROM public.store_ratings r JOIN public.stores s USING(store_id)
            WHERE r.store_id=shop AND r.id=ref FOR UPDATE OF r FOR SHARE OF s;
            PERFORM set_config('app.store_id',previous,true);
            RETURN current_row IS NOT NULL AND choice->'target'=current_row
               AND EXISTS (
                   SELECT FROM public.moderation_sessions m WHERE m.token=sid AND m.actor=person
                   AND m.expires_at>clock_timestamp()
                   AND m.seen_ratings->(ref::text)=jsonb_build_object(
                       'epoch',venue.moderation_epoch,'target',current_row)
               ) AND (
                   (choice->>'action'='publish' AND choice->>'reason'='verified'
                       AND current_row->>'status'<>'published') OR
                   (choice->>'action'='hold' AND choice->>'reason' IN ('invalid','duplicate')
                       AND current_row->>'status'<>'held')
               );
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION rating_target(text,uuid,jsonb) FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION issue_rating(sid text,person uuid,authority bigint,trial uuid,
            proof bytea,intent jsonb) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE choice jsonb:=intent->'decision'; cursor_id uuid:=(intent->>'after')::uuid;
        BEGIN
            PERFORM FROM public.moderation_operator(sid) m
            WHERE m.actor=person AND m.generation=authority AND m.credential IS NOT NULL;
            IF NOT FOUND OR trial IS NULL OR proof IS NULL OR octet_length(proof)<>64
                OR NOT EXISTS (SELECT FROM public.rating_scope WHERE actor=person)
                OR intent IS DISTINCT FROM jsonb_build_object('after',cursor_id,'decision',choice)
                THEN RETURN false; END IF;
            IF choice<>'null'::jsonb AND (cursor_id IS NOT NULL OR
                    public.rating_target(sid,person,choice) IS NOT TRUE)
                THEN RETURN false; END IF;
            INSERT INTO public.rating_trials(token,trial_id,challenge,intent,expires_at)
                SELECT sid,trial,proof,intent,least(s.expires_at,clock_timestamp()+interval '2 min')
                FROM public.moderation_sessions s
                WHERE s.token=sid AND s.expires_at>clock_timestamp()
                ON CONFLICT(token) DO UPDATE SET trial_id=excluded.trial_id,
                    challenge=excluded.challenge,intent=excluded.intent,
                    expires_at=excluded.expires_at,taken_by=NULL
                WHERE rating_trials.trial_id<>excluded.trial_id;
            RETURN FOUND;
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION issue_rating(text,uuid,bigint,uuid,bytea,jsonb) FROM PUBLIC
    """)
    op.execute("""
        CREATE FUNCTION take_rating(sid text,person uuid,authority bigint,trial uuid)
        RETURNS TABLE(challenge bytea)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM FROM public.moderation_operator(sid) m WHERE m.actor=person
                AND m.generation=authority AND m.credential IS NOT NULL;
            IF NOT FOUND THEN RETURN; END IF;
            RETURN QUERY UPDATE public.rating_trials t
            SET challenge=NULL,taken_by=pg_current_xact_id()
            WHERE t.token=sid AND t.trial_id=trial AND t.challenge IS NOT NULL
              AND t.expires_at>clock_timestamp() RETURNING OLD.challenge;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION take_rating(text,uuid,bigint,uuid) FROM PUBLIC")


def decide() -> None:
    op.execute("""
        CREATE FUNCTION finish_rating(sid text,person uuid,authority bigint,trial uuid,
            identifier bytea,prior bigint,observed bigint,intent jsonb) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            previous text:=coalesce(current_setting('app.store_id',true),'');
            choice jsonb:=intent->'decision'; request public.rating_trials%ROWTYPE;
            shop uuid:=(choice#>>'{target,store,id}')::uuid;
            ref uuid:=(choice#>>'{target,id}')::uuid;
        BEGIN
            PERFORM FROM public.moderation_operator(sid) m
            WHERE m.actor=person AND m.generation=authority AND m.credential=identifier;
            IF NOT FOUND THEN RETURN NULL; END IF;
            DELETE FROM public.rating_trials t WHERE t.token=sid AND t.trial_id=trial
                AND t.taken_by=pg_current_xact_id() RETURNING * INTO request;
            IF NOT FOUND OR request.intent IS DISTINCT FROM intent
                OR NOT EXISTS (SELECT FROM public.rating_scope WHERE actor=person)
                OR observed IS NULL OR observed NOT BETWEEN 0 AND 4294967295
                THEN RETURN NULL; END IF;
            IF choice<>'null'::jsonb AND
               public.rating_target(sid,person,choice) IS NOT TRUE THEN RETURN NULL; END IF;
            IF request.expires_at<=clock_timestamp() THEN RETURN NULL; END IF;
            UPDATE public.moderators SET counter=observed WHERE actor=person
                AND credential=identifier AND counter=prior
                AND (observed>prior OR (prior=0 AND observed=0));
            IF NOT FOUND THEN RETURN NULL; END IF;
            IF choice<>'null'::jsonb THEN
                PERFORM set_config('app.store_id',shop::text,true);
                UPDATE public.store_ratings SET revision=revision+1,reason=choice->>'reason',
                   status=CASE choice->>'action' WHEN 'publish' THEN 'published' ELSE 'held' END
                   WHERE store_id=shop AND id=ref;
                IF NOT FOUND THEN RAISE check_violation; END IF;
                INSERT INTO public.rating_receipts(id,actor,store_id,rating,revision,decision)
                    VALUES(trial,person,shop,ref,(choice#>>'{target,revision}')::bigint,choice);
                PERFORM set_config('app.store_id',previous,true);
            END IF;
            RETURN public.rating_page(sid,person,(intent->>'after')::uuid);
        END $$
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION finish_rating(
            text,uuid,bigint,uuid,bytea,bigint,bigint,jsonb) FROM PUBLIC
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve opt-ins and moderation receipts when reverting the application")
