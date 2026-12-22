"""Plataforma. Cadastro de hosts, lojas, acessos e recibos de edição."""

from alembic import op

revision = "0001_platform"
down_revision = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE store_hosts (
            store_id uuid PRIMARY KEY, host text NOT NULL UNIQUE,
            active boolean NOT NULL DEFAULT false,
            CHECK (host = lower(host))
        )
    """)
    op.execute("""
        CREATE VIEW active_hosts AS
        SELECT store_id, host FROM store_hosts WHERE active
    """)
    op.execute("""
        CREATE TABLE stores (
            store_id uuid PRIMARY KEY REFERENCES store_hosts(store_id),
            name text NOT NULL CHECK (char_length(btrim(name)) BETWEEN 1 AND 80),
            revision bigint NOT NULL DEFAULT 1 CHECK (revision > 0)
        )
    """)
    op.execute("""
        CREATE TABLE members (
            store_id uuid REFERENCES stores(store_id), actor uuid, email text NOT NULL,
            password_hash text NOT NULL, can_edit boolean NOT NULL DEFAULT false,
            PRIMARY KEY(store_id, actor), UNIQUE(store_id, email)
        )
    """)
    op.execute("""
        CREATE TABLE sessions (
            store_id uuid, actor uuid NOT NULL, token text, csrf text NOT NULL,
            started timestamptz NOT NULL DEFAULT now(),
            last_seen timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (store_id, token),
            FOREIGN KEY (store_id, actor) REFERENCES members (store_id, actor)
        )
    """)
    op.execute("""
        CREATE TABLE rename_receipts (
            store_id uuid, actor uuid, operation uuid,
            expected_tag text NOT NULL, requested_name text NOT NULL,
            saved_name text NOT NULL, saved_revision bigint NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (store_id, actor, operation),
            FOREIGN KEY (store_id, actor) REFERENCES members (store_id, actor)
        )
    """)
    for table in ("stores", "members", "sessions", "rename_receipts"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY tenant ON {table}
            USING (store_id = NULLIF(current_setting('app.store_id',true),'')::uuid)
            WITH CHECK (store_id = NULLIF(current_setting('app.store_id',true),'')::uuid)
        """)
    op.execute("GRANT SELECT ON active_hosts, stores, members TO grade_app")
    op.execute("GRANT UPDATE(name,revision) ON stores TO grade_app")
    op.execute("GRANT SELECT,INSERT,DELETE,UPDATE(last_seen) ON sessions TO grade_app")
    op.execute("GRANT SELECT,INSERT ON rename_receipts TO grade_app")


def downgrade() -> None:
    raise RuntimeError("Base com histórico de acesso. Exige restauração ou migração corretiva.")
