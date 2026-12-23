"""Reserve physical inputs and every affected shop hour in one transaction."""

from alembic import op

revision = "0027_capacity"
down_revision = "0026_team_sales"


def upgrade() -> None:
    tables()
    balances()
    locks()
    reserve()
    release()
    status()
    for signature in (
        "capacity_stock(uuid)",
        "capacity_remaining(uuid,uuid,timestamptz,integer)",
        "capacity_lock(uuid,timestamptz,integer,jsonb)",
        "capacity_reserve(uuid,uuid,timestamptz,integer,jsonb)",
        "capacity_release(uuid,uuid)",
        "capacity_status(uuid,uuid)",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC")


def tables() -> None:
    op.execute("""
        CREATE TABLE capacity_reservations(
            store_id uuid, campaign_id uuid,
            starts_at timestamptz NOT NULL,
            hours integer NOT NULL CHECK(hours BETWEEN 1 AND 72),
            units integer NOT NULL CHECK(units BETWEEN 1 AND 10*hours),
            materials jsonb NOT NULL CHECK(jsonb_typeof(materials)='object'),
            grid_revision bigint NOT NULL CHECK(grid_revision>=0),
            PRIMARY KEY(store_id,campaign_id),
            FOREIGN KEY(store_id,campaign_id) REFERENCES campaigns(store_id,id),
            CHECK(starts_at=date_trunc('hour',starts_at,'UTC'))
        )
    """)
    op.execute("""
        CREATE INDEX capacity_bench ON capacity_reservations(store_id,starts_at)
    """)
    op.execute("""
        CREATE TABLE capacity_history(
            store_id uuid, campaign_id uuid,
            sequence_no bigint GENERATED ALWAYS AS IDENTITY,
            actor uuid NOT NULL,
            action text NOT NULL CHECK(action IN ('reserve','adjust','release')),
            grid_revision bigint NOT NULL,
            starts_at timestamptz NOT NULL,
            hours integer NOT NULL CHECK(hours BETWEEN 1 AND 72),
            previous_materials jsonb NOT NULL,
            materials jsonb NOT NULL,
            recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY(store_id,campaign_id,sequence_no),
            FOREIGN KEY(store_id,campaign_id) REFERENCES campaigns(store_id,id),
            FOREIGN KEY(store_id,actor) REFERENCES members(store_id,actor)
        )
    """)
    scoped = "store_id=nullif(current_setting('app.store_id',true),'')::uuid"
    for name in ("capacity_reservations", "capacity_history"):
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {name} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY read_capacity ON {name}
            FOR SELECT TO grade_schema USING ({scoped})
        """)
        op.execute(f"""
            CREATE POLICY add_capacity ON {name}
            FOR INSERT TO grade_schema WITH CHECK ({scoped})
        """)
    op.execute(f"""
        CREATE POLICY amend_capacity ON capacity_reservations
        FOR UPDATE TO grade_schema USING ({scoped}) WITH CHECK ({scoped})
    """)
    op.execute(f"""
        CREATE POLICY return_capacity ON capacity_reservations
        FOR DELETE TO grade_schema USING ({scoped})
    """)


def balances() -> None:
    op.execute("""
        CREATE FUNCTION capacity_stock(shop uuid) RETURNS jsonb
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            SELECT jsonb_object_agg(material,free) FROM (
                SELECT m.material,500-coalesce(sum((r.materials->>m.material)::integer),0) AS free
                FROM (VALUES ('blue'),('white'),('green'),('shorts'),('socks')) m(material)
                LEFT JOIN public.capacity_reservations r ON r.store_id=shop
                GROUP BY m.material
            ) balances
        $$
    """)
    op.execute("""
        CREATE FUNCTION capacity_remaining(
            shop uuid,exclude_campaign uuid,first_hour timestamptz,span integer
        ) RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path=pg_catalog,pg_temp AS $$
            WITH calendar AS (
                SELECT first_hour + n*interval '1 hour' AS slot
                FROM generate_series(0,span-1) n
            ), balances AS (
                SELECT slot,10-coalesce(sum((r.units+r.hours-1)/r.hours),0) AS free
                FROM calendar LEFT JOIN public.capacity_reservations r
                    ON r.store_id=shop AND r.campaign_id IS DISTINCT FROM exclude_campaign
                    AND r.starts_at<=slot AND slot<r.starts_at+r.hours*interval '1 hour'
                GROUP BY slot
            )
            SELECT coalesce(jsonb_object_agg(
                to_char(slot AT TIME ZONE 'America/Sao_Paulo','YYYY-MM-DD"T"HH24:MI:SS')
                    ||'-03:00',free),'{}'::jsonb)
            FROM balances
        $$
    """)


def locks() -> None:
    # Empty hours have no rows to lock. Sort the entire set across both resource types
    # so overlapping runs never acquire them in opposite order. The hour key is UTC.
    op.execute("""
        CREATE FUNCTION capacity_lock(
            shop uuid,first_hour timestamptz,span integer,bundle jsonb
        ) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE resource bigint;
        BEGIN
            FOR resource IN
                SELECT DISTINCT hashtextextended('capacity/'||shop::text||'/'||token,0)
                FROM (
                    SELECT 'material/'||name AS token FROM jsonb_object_keys(bundle) name
                    UNION ALL
                    SELECT 'hour/'||(extract(epoch FROM first_hour)::bigint/3600+n)::text
                    FROM generate_series(0,span-1) n
                ) resources ORDER BY 1
            LOOP
                PERFORM pg_advisory_xact_lock(resource);
            END LOOP;
        END $$
    """)


def reserve() -> None:
    op.execute("""
        CREATE FUNCTION capacity_reserve(
            shop uuid,campaign uuid,first_hour timestamptz,span integer,bundle jsonb
        ) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            person uuid;
            revision bigint;
            prior public.capacity_reservations%ROWTYPE;
            total integer;
            stock jsonb;
            calendar jsonb;
        BEGIN
            person:=public.require_campaign_actor(shop);
            PERFORM public.require_catalog_publisher(shop,person);
            SELECT c.grid_revision INTO revision FROM public.campaigns c
            WHERE c.store_id=shop AND c.id=campaign AND c.phase IN ('review','released')
            FOR NO KEY UPDATE;
            IF NOT FOUND OR first_hour IS NULL OR NOT isfinite(first_hour)
                OR first_hour<>date_trunc('hour',first_hour,'UTC')
                OR span IS NULL OR span NOT BETWEEN 1 AND 72
                OR jsonb_typeof(bundle) IS DISTINCT FROM 'object' OR bundle='{}'::jsonb
                THEN RETURN false; END IF;
            IF EXISTS (
                SELECT FROM jsonb_each(bundle) m
                WHERE m.key NOT IN ('blue','white','green','shorts','socks')
                    OR jsonb_typeof(m.value)<>'number' OR m.value::text !~ '^[1-9][0-9]{0,2}$'
            ) THEN RETURN false; END IF;
            SELECT sum(value::integer) INTO total FROM jsonb_each_text(bundle);
            IF total>10*span THEN RETURN false; END IF;

            SELECT * INTO prior FROM public.capacity_reservations r
            WHERE r.store_id=shop AND r.campaign_id=campaign FOR NO KEY UPDATE;
            IF FOUND THEN
                IF prior.starts_at<>first_hour OR prior.hours<>span THEN RETURN false; END IF;
                IF prior.materials=bundle AND prior.grid_revision=revision THEN RETURN true; END IF;
            END IF;
            PERFORM public.capacity_lock(shop,first_hour,span,
                coalesce(prior.materials,'{}'::jsonb)||bundle);
            -- Fresh statements after every contested lock. Include our old material in
            -- the available balance and exclude our own previous load on the bench.
            IF prior.store_id IS NULL AND first_hour<=clock_timestamp() THEN RETURN false; END IF;
            stock:=public.capacity_stock(shop);
            calendar:=public.capacity_remaining(shop,campaign,first_hour,span);
            IF EXISTS (
                SELECT FROM jsonb_each_text(bundle) m
                WHERE m.value::integer>(stock->>m.key)::integer
                    +coalesce((prior.materials->>m.key)::integer,0)
            ) OR EXISTS (
                SELECT FROM jsonb_each_text(calendar) h
                WHERE h.value::integer<(total+span-1)/span
            ) THEN RETURN false; END IF;

            INSERT INTO public.capacity_reservations(
                store_id,campaign_id,starts_at,hours,units,materials,grid_revision)
            VALUES(shop,campaign,first_hour,span,total,bundle,revision)
            ON CONFLICT(store_id,campaign_id) DO UPDATE SET
                units=excluded.units,materials=excluded.materials,
                grid_revision=excluded.grid_revision;
            IF prior.materials IS DISTINCT FROM bundle THEN
                INSERT INTO public.capacity_history(
                    store_id,campaign_id,actor,action,grid_revision,starts_at,hours,
                    previous_materials,materials)
                VALUES(shop,campaign,person,
                    CASE WHEN prior.store_id IS NULL THEN 'reserve' ELSE 'adjust' END,
                    revision,first_hour,span,coalesce(prior.materials,'{}'::jsonb),bundle);
            END IF;
            RETURN true;
        END $$
    """)


def release() -> None:
    op.execute("""
        CREATE FUNCTION capacity_release(shop uuid,campaign uuid) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE
            person uuid;
            revision bigint;
            prior public.capacity_reservations%ROWTYPE;
        BEGIN
            person:=public.require_campaign_actor(shop);
            PERFORM public.require_catalog_publisher(shop,person);
            SELECT c.grid_revision INTO revision FROM public.campaigns c
            WHERE c.store_id=shop AND c.id=campaign
                AND c.phase IN ('review','released','refunding','cancelled') FOR NO KEY UPDATE;
            IF NOT FOUND THEN RETURN false; END IF;
            SELECT * INTO prior FROM public.capacity_reservations r
            WHERE r.store_id=shop AND r.campaign_id=campaign FOR NO KEY UPDATE;
            IF NOT FOUND THEN RETURN true; END IF;
            PERFORM public.capacity_lock(shop,prior.starts_at,prior.hours,prior.materials);
            DELETE FROM public.capacity_reservations r
            WHERE r.store_id=shop AND r.campaign_id=campaign;
            INSERT INTO public.capacity_history(
                store_id,campaign_id,actor,action,grid_revision,starts_at,hours,
                previous_materials,materials)
            VALUES(shop,campaign,person,'release',revision,prior.starts_at,prior.hours,
                prior.materials,'{}'::jsonb);
            RETURN true;
        END $$
    """)


def status() -> None:
    op.execute("""
        CREATE FUNCTION capacity_status(shop uuid,campaign uuid) RETURNS jsonb
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
        DECLARE result jsonb;
        BEGIN
            PERFORM public.require_catalog_publisher(shop,public.require_campaign_actor(shop));
            SELECT jsonb_build_object(
                'start',to_char(r.starts_at AT TIME ZONE 'America/Sao_Paulo',
                    'YYYY-MM-DD"T"HH24:MI:SS')||'-03:00',
                'hours',coalesce(r.hours,0),'units',coalesce(r.units,0),
                'materials',coalesce(r.materials,'{}'::jsonb),
                'remaining',public.capacity_remaining(shop,NULL,r.starts_at,r.hours),
                'stock',public.capacity_stock(shop)
            ) INTO result
            FROM public.campaigns c LEFT JOIN public.capacity_reservations r
                ON r.store_id=c.store_id AND r.campaign_id=c.id
            WHERE c.store_id=shop AND c.id=campaign;
            RETURN result;
        END $$
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve o consumo das ordens. Use migração corretiva ou restauração.")
