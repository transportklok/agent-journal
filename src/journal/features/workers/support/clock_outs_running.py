import contextvars
import threading
from collections.abc import Callable

from journal.features.workers.support.clock_out_run import ClockOutRun
from journal.support.rejection import Rejection


class ClockOutsRunning:
    """The workers whose clock-out runs now in this server, each on a thread of its own: a second clock-out of the same worker is refused at once while the first runs, the worker's command waits for its clock-out the seconds given, and the mark goes however the clock-out ends."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.workers: dict[int, ClockOutRun] = {}

    def answered(self, worker: int, refusal: Callable[[], str], run: ClockOutRun, seconds: float) -> int | None:
        with self.lock:
            busy = worker in self.workers
            if not busy:
                self.workers[worker] = run
        if busy:
            raise Rejection(refusal())
        threading.Thread(target=contextvars.copy_context().run, args=(self.ran, worker, run), name=f"clock-out-{worker}", daemon=True).start()
        try:
            return run.answer(seconds)
        finally:
            if run.ended.is_set():
                self.finished(worker, run)

    def ran(self, worker: int, run: ClockOutRun) -> None:
        try:
            run.run()
        finally:
            self.finished(worker, run)

    def finished(self, worker: int, run: ClockOutRun) -> None:
        """The worker is no longer marked as clocking out, unless a later clock-out of it has taken its place."""
        with self.lock:
            if self.workers.get(worker) is run:
                del self.workers[worker]

    def cancel(self, worker: int) -> None:
        """The running clock-out of the worker, if any, will not send the worker back when it ends."""
        with self.lock:
            run = self.workers.get(worker)
        if run is not None:
            run.cancel()

    def is_running(self, worker: int) -> bool:
        with self.lock:
            return worker in self.workers
