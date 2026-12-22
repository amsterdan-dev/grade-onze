import os

from sqlalchemy import URL, Engine, create_engine


def database(user: str, password_variable: str) -> Engine:
    return create_engine(
        URL.create(
            "postgresql+psycopg",
            username=user,
            password=os.getenv(password_variable),
            host=os.getenv("DB_HOST", "db"),
            database=os.getenv("DB_NAME", "grade"),
        ),
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )
