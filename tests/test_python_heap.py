from dataclasses import dataclass

from journal.db.row_cache import RowCache
from journal.features.faults.support.python_heap import PythonHeap


@dataclass(frozen=True)
class Note:
    text: str


def test_the_python_heap_counts_small_objects_held_as_live_and_inside_its_arenas():
    heap = PythonHeap()
    before = heap.use()
    kept = [(n, str(n)) for n in range(200000)]
    after = heap.use()
    assert after.used_kib - before.used_kib >= 8 * 1024, "two hundred thousand small tuples are counted in live objects"
    assert after.held_kib >= after.used_kib, "what live objects use lies inside the arenas held"
    assert kept


def test_the_row_cache_counts_the_reads_it_keeps_their_rows_and_their_size():
    cache = RowCache()
    for read in range(3):
        cache.rows(("notes",), ("select", read), lambda: [Note("x" * 1000) for _ in range(10)])
    use = cache.use()
    assert (use.reads, use.rows) == (3, 30)
    assert use.kib >= 30, "thirty rows of a thousand characters are counted at their size"
