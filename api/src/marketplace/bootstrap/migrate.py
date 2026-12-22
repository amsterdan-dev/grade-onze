"""Bound the whole upgrade, including connection and Alembic setup on Linux."""

import signal
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy.exc import DBAPIError


def expired(_number: int, _frame: object) -> None:
    raise TimeoutError


def upgrade(revision: str = "head") -> None:
    previous = signal.signal(signal.SIGALRM, expired)
    signal.alarm(20)
    try:
        command.upgrade(Config("alembic.ini"), revision)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def main() -> int:
    try:
        upgrade(sys.argv[1] if len(sys.argv) == 2 else "head")
    except TimeoutError:
        print("Prazo global da migração excedido. Conferir a revisão antes de retomar.")
        return 75
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) == "55P03":
            print("Migração adiada por disputa de bloqueio. Manter a versão anterior.")
            return 75
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
