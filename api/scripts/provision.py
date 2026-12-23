"""Only for ephemeral CI and a local PostgreSQL instance provisioned by Compose."""

import os
import sys
from uuid import UUID

import psycopg
from argon2 import PasswordHasher
from psycopg import sql
from sqlalchemy import Connection, text

from marketplace.bootstrap.database import database
from marketplace.bootstrap.migrate import upgrade


def prepare_roles() -> None:
    with psycopg.connect(
        host="db", dbname="grade", user="setup", password=os.environ["SETUP_PASSWORD"]
    ) as db:
        for role, env in (
            ("grade_schema", "MIGRATION_PASSWORD"),
            ("grade_app", "DB_PASSWORD"),
            ("grade_dispatch", "DISPATCH_PASSWORD"),
            ("grade_worker", "WORKER_PASSWORD"),
        ):
            if db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone() is None:
                db.execute(
                    sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                        sql.Identifier(role), sql.Literal(os.environ[env])
                    )
                )
        if os.getenv("REVIEW_PASSWORD"):
            if not db.execute("SELECT 1 FROM pg_roles WHERE rolname='grade_review'").fetchone():
                db.execute(
                    sql.SQL("CREATE ROLE grade_review LOGIN PASSWORD {}").format(
                        sql.Literal(os.environ["REVIEW_PASSWORD"])
                    )
                )
            db.execute("GRANT USAGE ON SCHEMA public TO grade_review")
        db.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        db.execute("GRANT CREATE, USAGE ON SCHEMA public TO grade_schema")
        db.execute("GRANT USAGE ON SCHEMA public TO grade_app,grade_dispatch,grade_worker")


def enable_local_review() -> None:
    if not os.getenv("REVIEW_PASSWORD"):
        return
    with database("grade_schema", "MIGRATION_PASSWORD").begin() as db:
        db.execute(
            text("""
          GRANT EXECUTE ON FUNCTION review_dossier(uuid),
          decide_application(uuid,text,text,bigint,text,text),
          issue_owner_invite(uuid,text,bytea),revoke_owner_invite(uuid,text,uuid),
          issue_team_invite(uuid,text,text,bytea),revoke_team_invite(uuid,text,text,uuid),
          inspect_team(uuid,text,text,text),team_receipt(uuid,text,text,text),
          apply_team_change(uuid,text,uuid,bigint,bigint,uuid,bigint,text,text,text)
          TO grade_review
        """)
        )
        db.execute(
            text("""
            GRANT EXECUTE ON FUNCTION issue_recovery(text,text,bytea),fail_recovery(uuid),
                recovery_candidate(text,bytea),consume_recovery(text,bytea,text),
                team_key_owner(text,text),lock_panel_host(text),panel_preview(text,text,uuid),
                issue_panel_trial(text,text,uuid,bigint,uuid,bytea,boolean,uuid,text,text),
                take_team_key_trial(text,text,uuid,bigint,uuid),
                finish_panel_roster(text,text,uuid,bigint,uuid,bytea,bytea,bigint,bigint),
                finish_panel_change(text,text,uuid,bigint,uuid,bytea,bigint,bigint,uuid,text)
            TO grade_app
            """)
        )


def seed_purchases(db: Connection) -> None:
    if (
        os.getenv("ENVIRONMENT") not in {"development", "test"}
        or not os.getenv("REVIEW_PASSWORD")
        or not db.scalar(text("SELECT to_regclass('public.demo_offers') IS NOT NULL"))
    ):
        return
    for index, host, cents in ((1, "aurora.localhost", 14990), (2, "mare.localhost", 15990)):
        shop = UUID(int=index)
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(shop)})
        # Re-running the seed must never undo a price change or a buyer revocation.
        db.execute(
            text("""
                WITH added AS (
                    INSERT INTO demo_offers(store_id,id,sku,name,unit_cents)
                    SELECT store_id,:offer,'ORLA-27','Camisa titular Orla 2027',:cents
                    FROM store_hosts WHERE store_id=:shop AND host=:host
                    ON CONFLICT DO NOTHING RETURNING store_id
                )
                INSERT INTO demo_buyers(store_id,actor)
                SELECT m.store_id,m.actor FROM members m JOIN added USING(store_id)
                WHERE m.actor=:actor AND m.email='lia@example.test' AND m.active
                ON CONFLICT DO NOTHING
            """),
            {
                "shop": shop,
                "host": host,
                "actor": UUID(int=101),
                "offer": UUID(int=300 + index),
                "cents": cents,
            },
        )
    db.execute(
        text("""
            GRANT EXECUTE ON FUNCTION demo_offer(uuid),authorize_demo_buyer(uuid,uuid),
                demo_receipts(uuid,uuid,uuid),save_demo_purchase(
                    uuid,uuid,uuid,uuid,uuid,text,bigint,text,integer,text,integer,timestamptz
                ) TO grade_app
        """)
    )


def seed_catalog(db: Connection, hasher: PasswordHasher) -> None:
    if (
        os.getenv("ENVIRONMENT") not in {"development", "test"}
        or not os.getenv("REVIEW_PASSWORD")
        or not db.scalar(text("SELECT to_regclass('public.catalog_items') IS NOT NULL"))
    ):
        return
    for index, host, email in (
        (1, "aurora.localhost", "lia@example.test"),
        (2, "mare.localhost", "rita@example.test"),
    ):
        shop = UUID(int=index)
        actor = UUID(int=100 + index)
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(shop)})
        # Only a newly provisioned item creates a grant. Neither deletion nor a
        # revoked binding may turn into a fresh authorization on the next boot.
        created = db.scalar(
            text("""
                INSERT INTO catalog_items(store_id,offer_id)
                SELECT o.store_id,o.id FROM demo_offers o JOIN store_hosts h USING(store_id)
                WHERE o.store_id=:shop AND h.host=:host AND h.active AND o.id=:offer
                    AND o.sku='ORLA-27'
                ON CONFLICT DO NOTHING RETURNING store_id
            """),
            {"shop": shop, "host": host, "offer": UUID(int=300 + index)},
        )
        if created is None:
            continue
        identity = {"shop": shop, "actor": actor, "email": email}
        if index == 2:
            db.execute(
                text("""
                    INSERT INTO members(store_id,actor,email,password_hash,can_edit)
                    VALUES (:shop,:actor,:email,:hash,true) ON CONFLICT DO NOTHING
                """),
                identity | {"hash": hasher.hash(os.environ["DEMO_PASSWORD"])},
            )
        db.execute(
            text("""
                INSERT INTO catalog_publishers(store_id,actor)
                SELECT store_id,actor FROM members WHERE store_id=:shop AND actor=:actor
                    AND email=:email AND active AND can_edit
                ON CONFLICT DO NOTHING
            """),
            identity,
        )
    db.execute(
        text("""
            GRANT EXECUTE ON FUNCTION lock_catalog(uuid,uuid),catalog_receipt(uuid,uuid,uuid),
                change_catalog(uuid,uuid,uuid,text,bigint,text,integer) TO grade_app
        """)
    )
    if db.scalar(text("SELECT to_regprocedure('public.demo_product(uuid,uuid)') IS NOT NULL")):
        db.execute(
            text("""
                GRANT EXECUTE ON FUNCTION demo_product(uuid,uuid),demo_products(uuid,text,integer),
                    catalog_products(uuid,uuid,text,integer),lock_product(uuid,uuid,text),
                    product_receipt(uuid,uuid,uuid),
                    change_product(uuid,uuid,uuid,text,text,bigint,text,integer,text[])
                TO grade_app
            """)
        )
    if db.scalar(text("SELECT to_regclass('public.listing_scope') IS NOT NULL")):
        db.execute(
            text("""
                GRANT EXECUTE ON FUNCTION product_held(uuid,uuid,text),
                    catalog_listing_page(uuid,uuid,text,integer) TO grade_app
            """)
        )


def seed_listings(db: Connection) -> None:
    if os.getenv("ENVIRONMENT") not in {"development", "test"} or not db.scalar(
        text("SELECT to_regclass('public.listing_scope') IS NOT NULL")
    ):
        return
    # An operator from a pre-0019 database also gets this grant exactly once.
    # Keep the marker after revocation, even if both bindings have been removed.
    operator = db.scalar(
        text("""
            UPDATE moderators SET listings_seeded=true WHERE actor=:actor
              AND email='operadora@example.test' AND active AND NOT listings_seeded
            RETURNING actor
        """),
        {"actor": UUID(int=201)},
    )
    if operator is not None:
        db.execute(
            text("""
                INSERT INTO listing_scope(actor,store_id)
                SELECT :actor,h.store_id FROM store_hosts h
                WHERE (h.store_id,h.host) IN (
                    (:first,'aurora.localhost'),(:second,'mare.localhost')
                ) ON CONFLICT DO NOTHING
            """),
            {"actor": operator, "first": UUID(int=1), "second": UUID(int=2)},
        )
    db.execute(
        text("""
            GRANT EXECUTE ON FUNCTION issue_listing(text,uuid,bigint,uuid,bytea,jsonb),
                take_listing(text,uuid,bigint,uuid),
                finish_listing(text,uuid,bigint,uuid,bytea,bigint,bigint,jsonb)
            TO grade_app
        """)
    )


def seed_ratings(db: Connection, hasher: PasswordHasher, password: str) -> None:
    if os.getenv("ENVIRONMENT") not in {"development", "test"} or not db.scalar(
        text("SELECT to_regclass('public.rating_scope') IS NOT NULL")
    ):
        return
    # Seed once. Revoking a store from an existing account survives the next start.
    actor = db.scalar(
        text("""
            INSERT INTO moderators(actor,email,password_hash)
            VALUES (:actor,'notas@example.test',:proof)
            ON CONFLICT DO NOTHING RETURNING actor
        """),
        {"actor": UUID(int=605), "proof": hasher.hash(password)},
    )
    if actor:
        db.execute(
            text("""
                INSERT INTO rating_scope(actor,store_id)
                SELECT :actor,h.store_id FROM store_hosts h
                WHERE (h.store_id,h.host) IN (
                    (:first,'aurora.localhost'),(:second,'mare.localhost')
                )
            """),
            {"actor": actor, "first": UUID(int=1), "second": UUID(int=2)},
        )
    db.execute(
        text("""
            GRANT EXECUTE ON FUNCTION public_scores(text),
                issue_rating(text,uuid,bigint,uuid,bytea,jsonb),
                take_rating(text,uuid,bigint,uuid),
                finish_rating(text,uuid,bigint,uuid,bytea,bigint,bigint,jsonb)
            TO grade_app
        """)
    )


def grant_checkout(db: Connection) -> None:
    if os.getenv("ENVIRONMENT") not in {"test", "development"} or not os.getenv("REVIEW_PASSWORD"):
        return
    if db.scalar(text("SELECT to_regclass('public.carts') IS NOT NULL")):
        db.execute(
            text("""
            GRANT EXECUTE ON FUNCTION cart_shop(uuid,text,text,text,text),
                cart_lock(uuid,uuid,uuid), cart_write(uuid,uuid,uuid,bigint,jsonb),
                cart_replay(uuid,uuid,uuid), cart_record(uuid,uuid,uuid,jsonb,jsonb)
            TO grade_app
        """)
        )
    if db.scalar(text("SELECT to_regclass('public.payment_orders') IS NOT NULL")):
        db.execute(
            text("""
            GRANT EXECUTE ON FUNCTION payment_open(uuid,uuid,bigint,uuid),
                payment_read(uuid,uuid),payment_adjust(uuid,uuid,uuid,bigint,text,uuid,integer),
                payment_retry(uuid,uuid,uuid),
                payment_simulate(uuid,uuid,text,uuid,uuid,uuid,uuid,bigint)
            TO grade_app
        """)
        )
        db.execute(
            text("""
            GRANT EXECUTE ON FUNCTION payment_read(uuid,uuid),payment_suspend(uuid,uuid,boolean),
                payment_simulate(uuid,uuid,text,uuid,uuid,uuid,uuid,bigint)
            TO grade_worker
        """)
        )

    if db.scalar(text("SELECT to_regclass('public.direct_orders') IS NOT NULL")):
        db.execute(
            text("""
            GRANT EXECUTE ON FUNCTION order_operation(uuid,uuid,boolean,text,uuid,jsonb),
                order_record(uuid,uuid,boolean,text,uuid,jsonb,uuid),
                create_direct_order(uuid,uuid,uuid,uuid,bigint,jsonb,timestamptz),
                order_page(uuid,uuid,boolean,uuid,uuid,uuid,boolean),
                cancel_direct_units(uuid,uuid,uuid,uuid,integer,uuid)
            TO grade_app
        """)
        )
    if db.scalar(text("SELECT to_regclass('public.stock_allocations') IS NOT NULL")):
        db.execute(text("GRANT EXECUTE ON FUNCTION stock_reserve(uuid,uuid,uuid) TO grade_app"))
    if db.scalar(
        text("SELECT to_regprocedure('public.payment_reconciliation(uuid,date)') IS NOT NULL")
    ):
        db.execute(
            text("""
            GRANT EXECUTE ON FUNCTION payment_reconciliation(uuid,date) TO grade_worker
        """)
        )


def seed_campaigns(db: Connection, hasher: PasswordHasher) -> None:
    if not os.getenv("REVIEW_PASSWORD") or not db.scalar(
        text("SELECT to_regclass('public.campaigns') IS NOT NULL")
    ):
        return
    for index, host in ((1, "aurora.localhost"), (2, "mare.localhost")):
        shop = UUID(int=index)
        db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(shop)})
        for actor, email in ((401, "ana@example.test"), (402, "bia@example.test")):
            db.execute(
                text("""
                WITH added AS (
                    INSERT INTO members(store_id,actor,email,password_hash,can_edit)
                    SELECT store_id,:actor,:email,:hash,false FROM store_hosts
                    WHERE store_id=:shop AND host=:host AND active
                    ON CONFLICT DO NOTHING RETURNING store_id,actor
                )
                INSERT INTO demo_buyers(store_id,actor)
                SELECT store_id,actor FROM added
            """),
                {
                    "shop": shop,
                    "actor": UUID(int=actor),
                    "email": email,
                    "host": host,
                    "hash": hasher.hash(os.environ["DEMO_PASSWORD"]),
                },
            )
    db.execute(
        text("""
        GRANT EXECUTE ON FUNCTION campaign_directory(uuid),campaign_detail(uuid,uuid,text),
            campaign_prior(uuid,uuid,text),campaign_record(uuid,uuid,uuid,text,text),
            campaign_offer(uuid,uuid,bigint,text,timestamptz,jsonb),
            campaign_enroll(uuid,uuid,text,bigint,text,uuid),
            campaign_choice(uuid,uuid,uuid,bigint,jsonb),campaign_advance(uuid,uuid,text,boolean)
        TO grade_app
    """)
    )
    if db.scalar(text("SELECT to_regclass('public.roster_assignments') IS NOT NULL")):
        db.execute(
            text("""
            GRANT EXECUTE ON FUNCTION roster_numbers(uuid,uuid),
                roster_assign(uuid,uuid,uuid,integer),roster_release(uuid,uuid,uuid)
            TO grade_app
        """)
        )
    if db.scalar(text("SELECT to_regclass('public.team_orders') IS NOT NULL")):
        db.execute(
            text("""
            GRANT EXECUTE ON FUNCTION team_open(uuid,uuid,uuid,bigint,jsonb),
                team_sales_for(uuid,uuid),team_void(uuid,uuid,uuid,uuid,uuid,boolean),
                team_expire_due(uuid,uuid)
            TO grade_app
        """)
        )
    if db.scalar(text("SELECT to_regclass('public.capacity_reservations') IS NOT NULL")):
        db.execute(
            text("""
            GRANT EXECUTE ON FUNCTION capacity_reserve(uuid,uuid,timestamptz,integer,jsonb),
                capacity_release(uuid,uuid),capacity_status(uuid,uuid) TO grade_app
        """)
        )
    if db.scalar(text("SELECT to_regclass('public.artwork_records') IS NOT NULL")):
        db.execute(
            text("""
            GRANT EXECUTE ON FUNCTION artwork_read(uuid,uuid,uuid),
                artwork_record(uuid,uuid,uuid,jsonb,jsonb) TO grade_app
        """)
        )
    if db.scalar(text("SELECT to_regclass('public.factory_orders') IS NOT NULL")):
        db.execute(
            text("""
            GRANT EXECUTE ON FUNCTION factory_revision(uuid,uuid),factory_read(uuid,uuid,uuid),
                factory_record(uuid,uuid,uuid,jsonb,jsonb,jsonb) TO grade_app
        """)
        )

    if db.scalar(text("SELECT to_regclass('public.fulfillment_events') IS NOT NULL")):
        db.execute(
            text("""
            GRANT EXECUTE ON FUNCTION fulfillment_scope(uuid,text,uuid),
                fulfillment_record(uuid,text,uuid,uuid,text,jsonb,jsonb) TO grade_app
        """)
        )
    if db.scalar(text("SELECT to_regclass('public.settlement_operators') IS NOT NULL")):
        db.execute(
            text("""
            GRANT EXECUTE ON FUNCTION settlement_view(uuid,date),
                settlement_event(uuid,uuid,uuid,text,bigint,text) TO grade_app
        """)
        )
        select_shop(db, UUID(int=1))
        db.execute(
            text("""INSERT INTO settlement_operators(store_id,actor)
            VALUES (:shop,:person) ON CONFLICT DO NOTHING"""),
            {"shop": UUID(int=1), "person": UUID(int=101)},
        )

    if db.scalar(
        text(
            "SELECT to_regprocedure('public.sales_report(uuid,date,date,integer,uuid,text)')"
            " IS NOT NULL"
        )
    ):
        db.execute(
            text(
                "GRANT EXECUTE ON FUNCTION sales_report(uuid,date,date,integer,uuid,text)"
                " TO grade_app"
            )
        )
    if db.scalar(text("SELECT to_regclass('public.artwork_creators') IS NOT NULL")):
        db.execute(
            text("GRANT EXECUTE ON FUNCTION artwork_context(uuid,uuid,boolean) TO grade_app")
        )
        select_shop(db, UUID(int=1))
        db.execute(
            text("""
            WITH created AS (
                INSERT INTO members(store_id,actor,email,password_hash,can_edit)
                SELECT store_id,:actor,'vera@example.test',:proof,false FROM store_hosts
                WHERE store_id=:shop AND host='aurora.localhost' AND active
                ON CONFLICT DO NOTHING RETURNING store_id,actor
            )
            INSERT INTO artwork_creators(store_id,actor) SELECT store_id,actor FROM created
            """),
            {
                "shop": UUID(int=1),
                "actor": UUID(int=403),
                "proof": hasher.hash(os.environ["DEMO_PASSWORD"]),
            },
        )
    if db.scalar(text("SELECT to_regclass('public.support_agents') IS NOT NULL")):
        db.execute(
            text("""
            GRANT EXECUTE ON FUNCTION support_candidate(text,text),
              support_start(text,text,uuid,text,text,text,text),support_end(text),
              support_user(text),support_proof(text),support_directory(text,uuid,uuid),
              support_target(text,uuid,uuid),support_replay(text,uuid,uuid,uuid,jsonb),
              support_record(text,uuid,uuid,uuid,jsonb),support_detail(text,uuid,uuid),
              support_incident(text,uuid,jsonb),
              support_cancel(text,uuid,uuid,uuid,integer,uuid)
            TO grade_app
        """)
        )
        secret = os.getenv("SUPPORT_PASSWORD")
        if secret:
            db.execute(
                text("""
                WITH created AS (
                  INSERT INTO support_agents(actor,email,password_hash)
                    VALUES(:staff,'atendimento@example.test',:proof)
                  ON CONFLICT DO NOTHING RETURNING actor
                )
                INSERT INTO support_roster(store_id,agent)
                  SELECT store_id,actor FROM store_hosts CROSS JOIN created
                  WHERE host IN ('aurora.localhost','mare.localhost')
                  ON CONFLICT DO NOTHING
                """),
                {"staff": UUID(int=301), "proof": hasher.hash(secret)},
            )


def select_shop(db: Connection, shop: UUID) -> None:
    db.execute(text("SELECT set_config('app.store_id',:shop,true)"), {"shop": str(shop)})


def seed() -> None:
    hasher = PasswordHasher()
    with database("grade_schema", "MIGRATION_PASSWORD").begin() as db:
        fixtures = [("aurora", "Aurora"), ("mare", "Maré"), ("suspensa", "Suspensa")]
        password = os.getenv("MODERATOR_PASSWORD")
        # The restore rehearsal also seeds an installation at 0002.
        moderation = (
            password
            and os.getenv("REVIEW_PASSWORD")
            and db.scalar(text("SELECT to_regclass('public.moderators') IS NOT NULL"))
        )
        if moderation:
            fixtures.extend([("campo", "Campo FC"), ("campo-sul", "Campo FC")])
        for index, (host, name) in enumerate(fixtures, start=1):
            store_id = UUID(int=index)
            db.execute(
                text("""
                INSERT INTO store_hosts(store_id,host,active)
                VALUES (:store,:host,:active) ON CONFLICT DO NOTHING
            """),
                {"store": store_id, "host": host + ".localhost", "active": host != "suspensa"},
            )
            db.execute(text("SELECT set_config('app.store_id',:id,true)"), {"id": str(store_id)})
            db.execute(
                text("""
                INSERT INTO stores(store_id,name) VALUES (:id,:name) ON CONFLICT DO NOTHING
            """),
                {"id": store_id, "name": name},
            )
            db.execute(
                text("""
                INSERT INTO members(store_id,actor,email,password_hash,can_edit)
                VALUES (:id,:actor,'lia@example.test',:hash,:edit) ON CONFLICT DO NOTHING
            """),
                {
                    "id": store_id,
                    "actor": UUID(int=101),
                    "hash": hasher.hash(os.environ["DEMO_PASSWORD"]),
                    "edit": index == 1,
                },
            )
        if password and moderation:
            db.execute(
                text("""
                    WITH added AS (
                        INSERT INTO moderators(actor,email,password_hash)
                        VALUES(:actor,'operadora@example.test',:password_hash)
                        ON CONFLICT(actor) DO NOTHING RETURNING actor
                    )
                    INSERT INTO moderation_scope(actor,store_id)
                    SELECT added.actor,h.store_id FROM added CROSS JOIN store_hosts h
                    WHERE (h.store_id,h.host) IN (
                        (:first,'campo.localhost'),(:second,'campo-sul.localhost')
                    )
                """),
                {
                    "actor": UUID(int=201),
                    "password_hash": hasher.hash(password),
                    "first": UUID(int=4),
                    "second": UUID(int=5),
                },
            )
            db.execute(
                text("""
                    GRANT EXECUTE ON FUNCTION moderation_candidate(text),
                        start_moderation(uuid,text,text),end_moderation(text),
                        moderation_operator(text),take_moderation(text,uuid,bigint,uuid),
                        issue_moderation(text,uuid,bigint,uuid,bytea,boolean,uuid,text,text,
                            bigint,text),
                        finish_moderation(text,uuid,bigint,uuid,bytea,bytea,bigint,bigint,
                            uuid,text,text,bigint,text)
                    TO grade_app
                """)
            )
            seed_listings(db)
            seed_ratings(db, hasher, password)
        seed_purchases(db)
        seed_catalog(db, hasher)
        grant_checkout(db)
        seed_campaigns(db, hasher)


if __name__ == "__main__":
    if os.getenv("ENVIRONMENT") not in {"development", "test"}:
        raise SystemExit("Somente ambientes locais de desenvolvimento ou teste")
    match sys.argv[1:]:
        case []:
            prepare_roles()
            upgrade()
            enable_local_review()
            seed()
        case ["previous"] if os.environ["ENVIRONMENT"] == "test":
            prepare_roles()
            upgrade("0002_tasks")
            seed()
        case ["roles"]:
            prepare_roles()
        case ["seed"]:
            seed()
        case _:
            raise SystemExit("Operação inválida")
