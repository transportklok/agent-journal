import threading
import time
from collections import OrderedDict
from concurrent.futures import Future
from typing import Callable

from journal.db.connection import Connection
from journal.support.response import Response

# how long a kept answer of a busy list is given again while none of its tables is written
FRESH_SECONDS = 2.0
# the most answers kept, the oldest dropped first
KEPT_ANSWERS = 200


class AnswerCache:
    """The answers of the viewer's busiest lists, given again for FRESH_SECONDS while none of the tables they name is written; a request for an answer that is being worked out waits for it rather than working it out a second time."""

    def __init__(self, database: Connection) -> None:
        self.versions = database.cache
        self._lock = threading.Lock()
        self._kept: OrderedDict[tuple, tuple[tuple[int, ...], float, Response]] = OrderedDict()
        self._working: dict[tuple, tuple[tuple[int, ...], Future]] = {}

    def answer(self, key: tuple, tables: tuple[str, ...], work: Callable[[], object]) -> object:
        with self._lock:
            versions = self.versions.table_versions(tables)
            kept = self._kept.get(key)
            if kept is not None and kept[0] == versions and time.monotonic() - kept[1] < FRESH_SECONDS:
                return kept[2]
            working = self._working.get(key)
            if working is not None and working[0] == versions:
                future = working[1]
            else:
                future = None
                self._working[key] = (versions, own := Future())
        if future is not None:
            return self.awaited(future, work)
        return self.worked(key, tables, versions, own, work)

    def worked(self, key: tuple, tables: tuple[str, ...], versions: tuple[int, ...], future: Future, work: Callable[[], object]) -> object:
        try:
            answer = work()
        except BaseException as fault:
            future.set_exception(fault)
            raise
        finally:
            with self._lock:
                if self._working.get(key, ((), None))[1] is future:
                    del self._working[key]
        self.kept(key, tables, versions, answer)
        future.set_result(answer)
        return answer

    def kept(self, key: tuple, tables: tuple[str, ...], versions: tuple[int, ...], answer: object) -> None:
        if not isinstance(answer, Response) or answer.status != 200:
            return
        with self._lock:
            if versions != self.versions.table_versions(tables):
                return
            self._kept[key] = (versions, time.monotonic(), answer)
            self._kept.move_to_end(key)
            while len(self._kept) > KEPT_ANSWERS:
                self._kept.popitem(last=False)

    @staticmethod
    def awaited(future: Future, work: Callable[[], object]) -> object:
        try:
            return future.result()
        except Exception:
            return work()
