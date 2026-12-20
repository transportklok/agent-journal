import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from journal.support.hook_timings import SLOW_SECONDS

SLOW_FILE = "slow-transactions.log"

# frames of the write funnel itself, passed over to find the code that asked for the transaction
FUNNEL_FILES = ("contextlib.py", "db/connection.py", "repositories/repository.py")


class SlowTransactions:
    """A line, in the server's log and in the runtime's slow-transactions file, for every transaction that held the write lock over a second, with the code that held it and the wait before it got the lock."""

    def __init__(self, runtime: Path) -> None:
        self.file = runtime / SLOW_FILE
        self.lock = threading.Lock()
        self.holder = ""

    def holding(self) -> None:
        self.holder = f"{threading.current_thread().name} {self.caller()}"

    def released(self) -> None:
        self.holder = ""

    def held(self, waited: float, seconds: float, blocked_by: str = "") -> None:
        if seconds <= SLOW_SECONDS and waited <= SLOW_SECONDS:
            return
        stamp = datetime.fromtimestamp(time.time(), timezone.utc).isoformat(timespec="milliseconds")
        line = f"{stamp} SLOW transaction held={round(seconds * 1000)}ms waited={round(waited * 1000)}ms thread={threading.current_thread().name} caller={self.caller()}"
        if waited > SLOW_SECONDS and blocked_by:
            line += f" blocked_by={blocked_by}"
        sys.stderr.write(line + "\n")
        sys.stderr.flush()
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with self.lock, self.file.open("a") as log:
            log.write(line + "\n")

    @staticmethod
    def caller() -> str:
        frame = sys._getframe(1)
        while frame is not None and (frame.f_code.co_filename.endswith(FUNNEL_FILES) or frame.f_code.co_filename == __file__):
            frame = frame.f_back
        if frame is None:
            return "unknown"
        path = frame.f_code.co_filename
        return f"{path[path.rfind('journal/'):] if 'journal/' in path else path}:{frame.f_lineno} {frame.f_code.co_name}"
