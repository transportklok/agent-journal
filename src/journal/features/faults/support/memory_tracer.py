import threading
import tracemalloc

TRACED_FRAMES = 10
IGNORED_FILES = (tracemalloc.__file__, "<frozen importlib._bootstrap>", "<frozen importlib._bootstrap_external>")


class MemoryTracer:
    """Traces the server's memory with tracemalloc between looks: the first look starts tracing, each later one lists what grew since the one before by the source line that allocated it, and stopping ends the tracing and drops the snapshot it held."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.previous = tracemalloc.Snapshot([], TRACED_FRAMES)

    def is_tracing(self) -> bool:
        return tracemalloc.is_tracing()

    def started(self) -> None:
        with self.lock:
            if not tracemalloc.is_tracing():
                tracemalloc.start(TRACED_FRAMES)
            self.previous = self.snapshot()

    def grown(self, key: str) -> list[tracemalloc.StatisticDiff]:
        """What grew since the last look, the most first; called only while tracing."""
        with self.lock:
            current = self.snapshot()
            grown = current.compare_to(self.previous, key)
            self.previous = current
        return [stat for stat in grown if stat.size_diff > 0]

    def traced_kib(self) -> tuple[int, int]:
        current, peak = tracemalloc.get_traced_memory()
        return current // 1024, peak // 1024

    def stopped(self) -> None:
        with self.lock:
            self.previous = tracemalloc.Snapshot([], TRACED_FRAMES)
            tracemalloc.stop()

    @staticmethod
    def snapshot() -> tracemalloc.Snapshot:
        return tracemalloc.take_snapshot().filter_traces([tracemalloc.Filter(False, name) for name in IGNORED_FILES])
