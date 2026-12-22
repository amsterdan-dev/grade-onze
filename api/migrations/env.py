from alembic import context

from marketplace.bootstrap.database import database

engine = database("grade_schema", "MIGRATION_PASSWORD")
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        connection.exec_driver_sql("SET LOCAL lock_timeout = '180ms'")
        connection.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
        connection.exec_driver_sql("SET LOCAL transaction_timeout = '15s'")
        context.run_migrations()
engine.dispose()
