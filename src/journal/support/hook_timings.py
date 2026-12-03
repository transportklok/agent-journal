import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

SLOW_SECONDS = 1.0


class HookTimings:
    """One line per hook request in the server's log: when it ended, its agent, hook type and status, its total milliseconds and the stages of it, and, for a request over a second, SLOW with the hook requests being handled and the threads alive."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.handling = 0

    @contextmanager
    def in_flight(self) -> Iterator[None]:
        with self.lock:
            self.handling += 1
        try:
            yield
        finally:
            with self.lock:
                self.handling -= 1

    def line(self, agent: str, hook_type: str, status: int, request_at: float, arrived_at: float, handled_at: float, ended_at: float) -> str:
        total = ended_at - request_at
        stamp = datetime.fromtimestamp(ended_at, timezone.utc).isoformat(timespec="milliseconds")
        text = f"{stamp} hook agent={agent} type={hook_type} status={status} total={self.ms(total)}ms before_read={self.ms(arrived_at - request_at)}ms wait={self.ms(handled_at - arrived_at)}ms handling={self.ms(ended_at - handled_at)}ms"
        if total <= SLOW_SECONDS:
            return text
        with self.lock:
            handling = self.handling
        return f"{text} SLOW in_flight={handling} threads={threading.active_count()}"

    def written(self, agent: str, hook_type: str, status: int, request_at: float, arrived_at: float, handled_at: float) -> None:
        sys.stderr.write(self.line(agent, hook_type, status, request_at, arrived_at, handled_at, time.time()) + "\n")
        sys.stderr.flush()

    @staticmethod
    def ms(seconds: float) -> int:
        return max(0, round(seconds * 1000))
