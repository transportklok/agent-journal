import sys
import threading
import time
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

from journal.config import Config
from journal.support.request_lanes import RequestLanes

SLOW_SECONDS = 1.0
ACCEPT_SECONDS = 0.1
SLOW_FILE = "slow-requests.log"


class HookTimings:
    """One line per hook request in the server's log: when it ended, its agent, hook type and status, its total milliseconds and the stages of it, and, for a request over a second, SLOW with the hook requests being handled, the threads alive and the named work running then (a merge, a plugin, a check); every request over a second, a hook or not, is also a line of its path, status and duration in the runtime's slow-requests file."""

    def __init__(self, config: Config, lanes: RequestLanes) -> None:
        self.config, self.lanes = config, lanes
        self.lock = threading.Lock()
        self.running: Counter[str] = Counter()

    @contextmanager
    def busy(self, name: str) -> Iterator[None]:
        with self.lock:
            self.running[name] += 1
        try:
            yield
        finally:
            with self.lock:
                self.running -= Counter({name: 1})

    def busy_names(self) -> str:
        with self.lock:
            return ",".join(f"{name}x{count}" if count > 1 else name for name, count in sorted(self.running.items())) or "none"

    def line(self, agent: str, hook_type: str, status: int, request_at: float, arrived_at: float, handled_at: float, ended_at: float) -> str:
        total = ended_at - request_at
        stamp = datetime.fromtimestamp(ended_at, timezone.utc).isoformat(timespec="milliseconds")
        text = f"{stamp} hook agent={agent} type={hook_type} status={status} total={self.ms(total)}ms before_read={self.ms(arrived_at - request_at)}ms wait={self.ms(handled_at - arrived_at)}ms handling={self.ms(ended_at - handled_at)}ms"
        if total <= SLOW_SECONDS:
            return text
        return f"{text} SLOW in_flight={self.lanes.hooks_in_flight()} threads={threading.active_count()} busy={self.busy_names()}"

    def slow_line(self, method: str, path: str, status: int, seconds: float, ended_at: float) -> str:
        stamp = datetime.fromtimestamp(ended_at, timezone.utc).isoformat(timespec="milliseconds")
        return f"{stamp} SLOW {method} {path} status={status} total={self.ms(seconds)}ms in_flight={self.lanes.hooks_in_flight()} threads={threading.active_count()} busy={self.busy_names()}"

    def slow(self, method: str, path: str, status: int, seconds: float) -> None:
        if seconds <= SLOW_SECONDS:
            return
        self._logged(self.slow_line(method, path, status, seconds, time.time()))

    def connection_error(self, client: object, fault: BaseException) -> None:
        self._logged(f"{self._stamp(time.time())} CONNECTION_ERROR client={client} fault={type(fault).__name__}: {fault}")

    def accept_wait(self, seconds: float) -> None:
        if seconds <= ACCEPT_SECONDS:
            return
        self._logged(f"{self._stamp(time.time())} SLOW_ACCEPT wait={self.ms(seconds)}ms in_flight={self.lanes.hooks_in_flight()} threads={threading.active_count()} busy={self.busy_names()}")

    @staticmethod
    def _stamp(at: float) -> str:
        return datetime.fromtimestamp(at, timezone.utc).isoformat(timespec="milliseconds")

    def _logged(self, line: str) -> None:
        sys.stderr.write(line + "\n")
        sys.stderr.flush()
        file = self.config.home / "runtime" / SLOW_FILE
        file.parent.mkdir(parents=True, exist_ok=True)
        with self.lock, file.open("a") as log:
            log.write(line + "\n")

    def written(self, agent: str, hook_type: str, status: int, request_at: float, arrived_at: float, handled_at: float) -> None:
        sys.stderr.write(self.line(agent, hook_type, status, request_at, arrived_at, handled_at, time.time()) + "\n")
        sys.stderr.flush()

    @staticmethod
    def ms(seconds: float) -> int:
        return max(0, round(seconds * 1000))
