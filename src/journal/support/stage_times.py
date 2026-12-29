import threading
import time
from contextlib import contextmanager

from journal.support.stage_total import StageTotal


class StageTimes:
    """The time each stage of the journal's work took, totalled per stage in memory until the Developer numbers take them, so what it holds grows with the stages there are, never with the times measured: reading a feature's facts, each listener of a hook, recording its entry, and a hook's time before the server read it and before it was handled."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.totals: dict[str, StageTotal] = {}

    @contextmanager
    def timed(self, stage: str):
        began = time.perf_counter()
        try:
            yield
        finally:
            self.add(stage, time.perf_counter() - began)

    def add(self, stage: str, seconds: float) -> None:
        with self.lock:
            self.totals[stage] = self.totals.get(stage, StageTotal(stage, 0, 0, 0)).added(round(seconds * 1000))

    def drained(self) -> list[StageTotal]:
        with self.lock:
            totals, self.totals = self.totals, {}
        return list(totals.values())
