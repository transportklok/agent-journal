import threading
import tracemalloc

TRACED_FRAMES = 10
IGNORED_FILES = (tracemalloc.__file__, "<frozen importlib._bootstrap>", "<frozen importlib._bootstrap_external>")
GROUPINGS = ("lineno", "traceback")


class MemoryTracer:
    """Traces the server's memory with tracemalloc between looks: the first look starts tracing, each later one lists what grew since the one before by the source line that allocated it, and stopping ends the tracing. Between looks it keeps only the totals per line and per stack, never the snapshot, whose one entry per live block costs a multiple of the memory it traces."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.previous: dict[str, dict[tracemalloc.Traceback, tracemalloc.Statistic]] = {}

    def is_tracing(self) -> bool:
        return tracemalloc.is_tracing()

    def started(self) -> None:
        with self.lock:
            if not tracemalloc.is_tracing():
                tracemalloc.start(TRACED_FRAMES)
            self.previous = self.totals()

    def grown(self, key: str) -> list[tracemalloc.StatisticDiff]:
        """What grew since the last look, the most first; called only while tracing."""
        with self.lock:
            current = self.totals()
            before = self.previous.get(key, {})
            self.previous = current
        grown = [self.difference(stat, before.get(traceback)) for traceback, stat in current[key].items()]
        return sorted((stat for stat in grown if stat.size_diff > 0), key=lambda stat: stat.size_diff, reverse=True)

    @staticmethod
    def difference(stat: tracemalloc.Statistic, before: tracemalloc.Statistic | None) -> tracemalloc.StatisticDiff:
        size, count = (before.size, before.count) if before else (0, 0)
        return tracemalloc.StatisticDiff(stat.traceback, stat.size, stat.size - size, stat.count, stat.count - count)

    def traced_kib(self) -> tuple[int, int]:
        current, peak = tracemalloc.get_traced_memory()
        return current // 1024, peak // 1024

    def stopped(self) -> None:
        with self.lock:
            self.previous = {}
            tracemalloc.stop()

    @staticmethod
    def totals() -> dict[str, dict[tracemalloc.Traceback, tracemalloc.Statistic]]:
        snapshot = tracemalloc.take_snapshot().filter_traces([tracemalloc.Filter(False, name) for name in IGNORED_FILES])
        return {key: {stat.traceback: stat for stat in snapshot.statistics(key)} for key in GROUPINGS}
