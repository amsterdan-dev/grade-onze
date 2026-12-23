"""Keep creation separate from acceptance, even when a captain edits the catalog."""

from alembic import op
from sqlalchemy import text

revision = "0040_art_authors"
down_revision = "0039_ratings"


def extend(signature: str, before: str, after: str) -> None:
    db = op.get_bind()
    source = db.scalar(
        text("SELECT pg_get_functiondef(CAST(:fn AS regprocedure))"), {"fn": "public." + signature}
    )
    if not source or source.count(before) != 1:
        raise RuntimeError(f"Unexpected definition of {signature}")
    db.exec_driver_sql(source.replace(before, after).replace("%", "%%"))


def upgrade() -> None:
    op.execute("""
        CREATE TABLE artwork_creators(
            store_id uuid, actor uuid, PRIMARY KEY(store_id,actor),
            FOREIGN KEY(store_id,actor) REFERENCES members
        )
    """)
    op.execute("ALTER TABLE artwork_creators ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE artwork_creators FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY in_store ON artwork_creators TO grade_schema
            USING (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
            WITH CHECK (store_id=nullif(current_setting('app.store_id',true),'')::uuid)
    """)
    op.execute("""
        CREATE FUNCTION artwork_creator(shop uuid,person uuid) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        BEGIN
            PERFORM FROM public.artwork_creators a WHERE a.store_id=shop AND a.actor=person
                FOR SHARE;
            RETURN FOUND;
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION artwork_creator(uuid,uuid) FROM PUBLIC")
    extend(
        "campaign_directory(uuid)",
        "RETURN jsonb_build_object('editor',editor,",
        """RETURN jsonb_build_object('editor',editor,
            'creations',CASE WHEN public.artwork_creator(shop,person) THEN COALESCE((
                SELECT jsonb_agg(jsonb_build_object('id',c.id,'team',c.rules->>'name',
                    'model',c.rules->>'model','grid_revision',c.grid_revision,
                    'art_policy',coalesce(c.rules->>'art_policy','joint'))
                    ORDER BY c.created_at DESC,c.id)
                FROM public.campaigns c WHERE c.store_id=shop AND c.phase IN ('review','released')
            ),'[]'::jsonb) ELSE '[]'::jsonb END,""",
    )
    extend(
        "campaign_record(uuid,uuid,uuid,text,text)",
        ") THEN PERFORM public.require_catalog_publisher(shop,person); END IF;",
        """) AND NOT (verb IS NOT DISTINCT FROM 'publish'
                AND public.artwork_creator(shop,person) AND EXISTS(
                    SELECT FROM public.campaigns c WHERE c.store_id=shop AND c.id=campaign
                        AND c.phase IN ('review','released')
                )) THEN PERFORM public.require_catalog_publisher(shop,person); END IF;""",
    )
    context()
    authors()
    record()


def context() -> None:
    op.execute("""
        CREATE FUNCTION artwork_context(shop uuid,campaign uuid,writing boolean)
        RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid; team public.campaigns%ROWTYPE;
        BEGIN
            person:=public.require_campaign_actor(shop);
            IF NOT public.artwork_creator(shop,person) THEN RETURN NULL; END IF;
            IF writing THEN
                SELECT * INTO team FROM public.campaigns c WHERE c.store_id=shop AND c.id=campaign
                    FOR NO KEY UPDATE;
            ELSE
                SELECT * INTO team FROM public.campaigns c WHERE c.store_id=shop AND c.id=campaign
                    FOR SHARE;
            END IF;
            IF NOT FOUND OR team.phase NOT IN ('review','released')
                THEN RAISE insufficient_privilege;
            END IF;
            -- A captain keeps their ordinary approval path, with the same authorship guard.
            IF team.captain=person THEN RETURN NULL; END IF;
            RETURN jsonb_build_object(
                'phase',team.phase,'grid_revision',team.grid_revision,
                'profile',team.rules->>'profile',
                'policy',coalesce(team.rules->>'art_policy','joint'),'art',team.rules->'art',
                'order_revision',coalesce((SELECT f.revision FROM public.factory_orders f
                    WHERE f.store_id=shop AND f.campaign_id=campaign),0),
                'totals',coalesce((SELECT jsonb_agg(t ORDER BY component,size) FROM (
                    SELECT CASE WHEN k.name<>'kit' THEN k.name
                        WHEN m.choices->>'role'='keeper' THEN 'green'
                        ELSE 'blue' END AS component,
                        k.size,count(*) AS units
                    FROM public.team_orders o JOIN public.team_lines l USING(store_id,order_id)
                    JOIN public.campaign_members m ON m.store_id=o.store_id
                        AND m.campaign_id=o.campaign_id AND m.id=o.member_id
                    CROSS JOIN LATERAL jsonb_each_text(m.choices->'sizes') k(name,size)
                    WHERE o.store_id=shop AND o.campaign_id=campaign AND o.paid_at IS NOT NULL
                        AND (k.name=l.group_name OR
                            (l.group_name='kit' AND k.name IN ('shorts','socks')))
                        AND NOT EXISTS (SELECT FROM public.team_cancellations x
                            WHERE x.store_id=o.store_id AND x.order_id=o.order_id
                                AND x.line_id=l.id)
                    GROUP BY 1,2
                ) t),'[]'::jsonb));
        END $$
    """)
    op.execute("REVOKE ALL ON FUNCTION artwork_context(uuid,uuid,boolean) FROM PUBLIC")


def authors() -> None:
    # Reconstruct each revision independently. Approval receipts never change authorship.
    op.execute("""
        CREATE FUNCTION art_is_captain(shop uuid,campaign uuid,part text)
        RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp
        AS $$
            SELECT coalesce(c.captain=coalesce(
                (SELECT a.actor FROM public.artwork_records a
                    WHERE a.store_id=shop AND a.campaign_id=campaign
                        AND a.receipt->>'action'='publish'
                        AND a.receipt->'proofs' @>
                            jsonb_build_array(jsonb_build_object('group',part))
                    ORDER BY a.seq DESC LIMIT 1),
                (SELECT p.publisher FROM public.campaign_proposals p
                    WHERE p.store_id=shop AND p.campaign_id=campaign
                    ORDER BY p.revision DESC LIMIT 1)
            ),true) FROM public.campaigns c WHERE c.store_id=shop AND c.id=campaign
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION art_is_captain(uuid,uuid,text) FROM PUBLIC")
    op.execute("""
        CREATE OR REPLACE FUNCTION artwork_read(shop uuid,campaign uuid,command uuid)
        RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid; result jsonb; part text; titles jsonb;
        BEGIN
            person:=public.require_campaign_actor(shop);
            SELECT c.rules->'art' INTO titles FROM public.campaigns c WHERE c.store_id=shop
                AND c.id=campaign AND (c.captain=person OR public.campaign_editor(shop,person)
                    OR (c.phase IN ('review','released') AND public.artwork_creator(shop,person)));
            IF NOT FOUND THEN RAISE insufficient_privilege; END IF;
            IF command IS NOT NULL THEN
                RETURN (SELECT a.receipt FROM public.artwork_records a
                    WHERE a.store_id=shop AND a.campaign_id=campaign
                    AND a.actor=person AND a.operation=command);
            END IF;
            SELECT a.versions INTO result FROM public.artwork_records a
                WHERE a.store_id=shop AND a.campaign_id=campaign ORDER BY seq DESC LIMIT 1;
            result:=coalesce(result,'{}'::jsonb);
            FOR part IN SELECT jsonb_object_keys(titles) LOOP
                result:=jsonb_set(result,ARRAY[part],coalesce(result->part,'{}'::jsonb)
                    || jsonb_build_object('author_is_captain',
                        public.art_is_captain(shop,campaign,part)));
            END LOOP;
            RETURN result;
        END $$
    """)


def record() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION artwork_record(shop uuid,campaign uuid,command uuid,
            receipt_data jsonb,versions_data jsonb)
        RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE person uuid; team public.campaigns%ROWTYPE; prior jsonb; part text;
            publishing boolean; selected boolean; next_version jsonb; old_version jsonb;
        BEGIN
            person:=public.require_campaign_actor(shop);
            SELECT * INTO team FROM public.campaigns c
                WHERE c.store_id=shop AND c.id=campaign AND c.phase IN ('review','released')
                AND c.grid_revision=(receipt_data->>'grid_revision')::bigint FOR NO KEY UPDATE;
            IF NOT FOUND THEN RAISE check_violation; END IF;
            publishing:=receipt_data->>'action'='publish';
            IF publishing THEN
                IF NOT public.artwork_creator(shop,person) THEN
                    PERFORM public.require_catalog_publisher(shop,person);
                END IF;
            ELSIF receipt_data->>'action' IS DISTINCT FROM 'approve' OR team.captain<>person
                OR EXISTS(SELECT FROM jsonb_array_elements(receipt_data->'proofs') p
                    WHERE public.art_is_captain(shop,campaign,p->>'group'))
                THEN RAISE insufficient_privilege;
            END IF;
            IF jsonb_array_length(receipt_data->'proofs') IS DISTINCT FROM
                (CASE WHEN publishing OR team.rules->>'art_policy'='group' THEN 1
                 ELSE (SELECT count(*) FROM jsonb_object_keys(team.rules->'art')) END)
                OR EXISTS(SELECT FROM jsonb_array_elements(receipt_data->'proofs') p
                    GROUP BY p->>'group' HAVING count(*)<>1
                        OR NOT coalesce((team.rules->'art') ? (p->>'group'),false))
                THEN RAISE check_violation;
            END IF;
            prior:=public.artwork_read(shop,campaign,NULL);
            FOR part IN SELECT jsonb_object_keys(team.rules->'art') LOOP
                selected:=(receipt_data->'proofs') @> jsonb_build_array(
                    jsonb_build_object('group',part));
                next_version:=versions_data->part;
                old_version:=prior->part;
                IF (next_version->>'revision')::int IS DISTINCT FROM
                    coalesce((old_version->>'revision')::int,1)
                        + (CASE WHEN selected AND publishing THEN 1 ELSE 0 END)
                    OR (NOT (selected AND publishing) AND next_version->>'sponsor'
                        IS DISTINCT FROM coalesce(old_version->>'sponsor','Grade Onze'))
                    THEN RAISE check_violation;
                END IF;
                IF selected AND publishing AND (
                    coalesce(char_length(next_version->>'sponsor'),0) NOT BETWEEN 2 AND 36
                    OR (next_version->>'sponsor'=coalesce(old_version->>'sponsor','Grade Onze')
                        AND (team.captain=person OR NOT public.art_is_captain(shop,campaign,part))))
                    THEN RAISE check_violation;
                END IF;
                IF next_version ? 'accepted' AND (
                    (selected AND publishing) OR
                    (publishing AND coalesce(team.rules->>'art_policy','joint')='joint') OR
                    (NOT selected AND next_version->'accepted'
                        IS DISTINCT FROM old_version->'accepted') OR
                    public.art_is_captain(shop,campaign,part))
                    THEN RAISE insufficient_privilege;
                END IF;
            END LOOP;
            INSERT INTO public.artwork_records(
                    store_id,campaign_id,actor,operation,receipt,versions)
                VALUES(shop,campaign,person,command,receipt_data,versions_data);
        END $$
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve as autorias e os aceites. Use migração corretiva ou restauração.")
