import signal
from pathlib import Path
from threading import Event
from types import FrameType

from marketplace.modules.platform.application.cleanup import drain
from marketplace.modules.platform.infrastructure.cleanup import Dispatcher, Executor
from marketplace.observability import signals

from .database import database


def main() -> None:
    stopping = Event()

    def stop(_signal: int, _frame: FrameType | None) -> None:
        stopping.set()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    dispatch = database("grade_dispatch", "DISPATCH_PASSWORD")
    worker = database("grade_worker", "WORKER_PASSWORD")
    queue = Dispatcher(dispatch)
    executor = Executor(worker)
    try:
        while not stopping.is_set():
            with signals.attempt("dispatcher"):
                queue.schedule()
                queue.health()
                drain(queue.claim, executor.run, stopping.is_set)
            Path("/tmp/heartbeat").touch()
            stopping.wait(10)
    finally:
        dispatch.dispose()
        worker.dispose()


if __name__ == "__main__":
    main()
