import signal
from pathlib import Path
from threading import Event
from types import FrameType

from marketplace.modules.platform.application.cleanup import clean_sessions
from marketplace.modules.platform.infrastructure.cleanup import SessionCleanup

from .database import database


def main() -> None:
    stopping = Event()

    def drain(_signal: int, _frame: FrameType | None) -> None:
        stopping.set()

    signal.signal(signal.SIGTERM, drain)
    signal.signal(signal.SIGINT, drain)
    engine = database("grade_app", "DB_PASSWORD")
    cleanup = SessionCleanup(engine)
    try:
        while not stopping.is_set():
            clean_sessions(cleanup.stores(), cleanup.delete_expired, stopping.is_set)
            Path("/tmp/heartbeat").touch()
            stopping.wait(60)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
