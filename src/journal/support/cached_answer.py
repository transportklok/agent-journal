import threading
import time
from typing import Callable, Generic, TypeVar

from journal.support.timeout import Timeout

T = TypeVar("T")


class CachedAnswer(Generic[T]):
    """An answer that takes long to get, such as a program's status or a round trip: stored and returned at once, so no request waits on it; one older than its time is requested again on a thread of its own, one request at a time, and the next reader gets the new answer."""

    def __init__(self, inquiry: Callable[[], T], retention: float, first: T) -> None:
        self.ask, self.kept_for = inquiry, retention
        self.value, self.asked_at, self.asked_on = first, 0.0, 0.0
        self._asking = threading.Lock()

    def time(self) -> T:
        expired = not self.asked_at or Timeout.seconds(self.kept_for).started(self.asked_at).is_elapsed(time.monotonic())
        if expired and self._asking.acquire(blocking=False):
            threading.Thread(target=self.repeat, name="kept-answer", daemon=True).start()
        return self.value

    def supplied(self) -> T:
        return self.time() if self.asked_on else self.is_recent()

    def is_recent(self) -> T:
        self.value, self.asked_at, self.asked_on = self.ask(), time.monotonic(), time.time()
        return self.value

    def discard(self) -> None:
        self.asked_at = 0.0

    def is_asking(self) -> bool:
        return self._asking.locked()

    def drop(self) -> None:
        self.asked_at = self.asked_on = 0.0

    def repeat(self) -> None:
        try:
            self.is_recent()
        finally:
            self._asking.release()
