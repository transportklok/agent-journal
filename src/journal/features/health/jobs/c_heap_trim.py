from journal.engine.job import Job
from journal.features.faults.support.c_heap import CHeap

# free memory inside glibc's heap past which it is handed back: a spike of reads leaves a gigabyte free there, counted in the server's RSS
FREE_KIB_LIMIT = 128 * 1024


class CHeapTrim(Job):
    """Every minute the memory that lies free inside the C heap past a limit is handed back to the system, so the server's RSS falls back to what it uses after a spike."""

    interval_seconds = 60.0

    def __init__(self, heap: CHeap) -> None:
        self.heap = heap

    def tick(self, time: float) -> None:
        use = self.heap.use()
        if use and use.free_kib > FREE_KIB_LIMIT:
            self.heap.trimmed()
