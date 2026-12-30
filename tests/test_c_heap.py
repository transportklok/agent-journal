import ctypes
import threading

from journal.features.faults.support.c_heap import ARENA_MAX, CHeap
from journal.features.health.jobs.c_heap_trim import FREE_KIB_LIMIT, CHeapTrim


def test_threads_started_after_the_cap_open_no_arena_past_it():
    heap = CHeap()
    heap.capped()
    before = heap.use().arenas
    started = threading.Barrier(12)

    def allocate() -> None:
        kept = [bytes(4096) for _ in range(64)]
        started.wait()
        assert kept

    threads = [threading.Thread(target=allocate) for _ in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert heap.use().arenas <= max(before, ARENA_MAX), "twelve threads at once share the capped arenas instead of opening one each"


def test_the_use_counts_a_block_held_as_in_use_and_inside_what_the_heap_holds():
    heap = CHeap()
    before = heap.use()
    kept = bytearray(8 * 1024 * 1024)
    after = heap.use()
    assert after.used_kib - before.used_kib >= 8 * 1024
    assert after.held_kib >= after.used_kib
    assert kept


def resident_kib() -> int:
    return int(open("/proc/self/status").read().split("VmRSS:")[1].split()[0])


def test_a_trim_hands_back_the_pages_left_free_inside_the_heap_after_a_spike():
    heap = CHeap()
    libc = heap.libc
    libc.malloc.restype, libc.malloc.argtypes, libc.memset.argtypes = ctypes.c_void_p, [ctypes.c_size_t], [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t]
    blocks = [libc.malloc(4096) for _ in range(40000)]
    for block in blocks:
        libc.memset(block, 1, 4096)
    for block in blocks[:-1]:
        libc.free(block)
    spiked = resident_kib()
    heap.trimmed()
    assert spiked - resident_kib() > 64 * 1024, "the 160 MB freed below one block still held is no longer resident"
    libc.free(blocks[-1])


def test_the_trim_job_hands_the_heap_back_once_it_holds_more_free_than_its_limit():
    trims = []
    heap = CHeap()
    heap.trimmed = lambda: trims.append(True)
    blocks = [bytearray(64 * 1024) for _ in range(2 * FREE_KIB_LIMIT // 64)]
    last = blocks[-1]
    del blocks
    CHeapTrim(heap).tick(0.0)
    assert trims, "past the limit of free memory inside the heap the job hands it back"
    assert last
