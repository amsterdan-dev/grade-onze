from alembic import context

from marketplace.bootstrap.database import database

engine = database("grade_schema", "MIGRATION_PASSWORD")
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
