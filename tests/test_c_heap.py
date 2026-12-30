import threading

from journal.features.faults.support.c_heap import ARENA_MAX, CHeap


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
