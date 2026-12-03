from journal.features.workers.support.memory_room import MemoryRoom


def test_with_room_above_the_floor_the_test_budget_stands_and_workers_are_sent():
    room = MemoryRoom(free_megabytes=20000, floor_megabytes=8192)
    assert room.test_runs(3) == 3 and not room.is_short()


def test_under_the_floor_one_test_run_goes_at_a_time_and_no_worker_is_sent():
    """3 Dec: the host stood at 99% memory pressure while 55 workers and their test stacks ran."""
    room = MemoryRoom(free_megabytes=6000, floor_megabytes=8192)
    assert room.test_runs(3) == 1 and room.is_short()
    assert "6000 MB" in room.refusal() and "8192 MB" in room.refusal()


def test_under_half_the_floor_no_new_test_run_starts():
    assert MemoryRoom(free_megabytes=3000, floor_megabytes=8192).test_runs(3) == 0


def test_an_unknown_free_memory_or_a_floor_of_zero_holds_nothing():
    assert MemoryRoom(free_megabytes=0, floor_megabytes=8192).test_runs(3) == 3
    assert MemoryRoom(free_megabytes=1000, floor_megabytes=0).test_runs(3) == 3
