import re
import threading
import time
from contextlib import contextmanager
from types import SimpleNamespace

from journal.db.row_cache import RowCache
from journal.features.workers.jobs.worker_watch import RESUME_BATCH, RESUME_PACE_SECONDS, WorkerWatch
from journal.support.hook_timings import HookTimings
from tests.test_server import boot, call, server  # noqa: F401


def test_a_hook_line_names_its_stages_and_a_slow_one_the_threads(monkeypatch):
    timings = HookTimings()
    quick = timings.line("claude", "PreToolUse", 200, 100.000, 100.004, 100.006, 100.020)
    assert re.match(r"\d{4}-\d\d-\d\dT[\d:.]+\+00:00 hook agent=claude type=PreToolUse status=200 total=20ms before_read=4ms wait=2ms handling=14ms$", quick), quick
    with timings.in_flight():
        slow = timings.line("claude", "Stop", 200, 100.0, 100.1, 101.5, 102.0)
    assert slow.endswith("total=2000ms before_read=100ms wait=1400ms handling=500ms SLOW in_flight=1 threads=%d" % threading.active_count()), slow


def test_every_hook_request_writes_one_line_to_the_log(server, capsys):  # noqa: F811
    call(server, "POST", "/hooks/claude", {"hook_event_name": "SessionStart", "session_id": "timed", "source": "startup"})
    lines = [line for line in capsys.readouterr().err.splitlines() if " hook agent=claude type=SessionStart " in line]
    assert len(lines) == 1 and "status=200" in lines[0], lines


def test_a_waiting_thread_wakes_when_the_table_is_written_and_not_before():
    cache = RowCache()
    began = time.monotonic()
    assert cache.waited("entries", 0, 0.05) == 0 and time.monotonic() - began >= 0.05, "nothing written: the wait ends on its time"
    threading.Timer(0.05, lambda: cache.changed("entries")).start()
    began = time.monotonic()
    assert cache.waited("entries", 0, 5.0) == 1 and time.monotonic() - began < 2.0, "a write wakes it at once"
    assert cache.waited("entries", 0, 5.0) == 1, "a version already moved is answered without waiting"


def test_a_restart_starts_the_cut_off_workers_a_few_at_a_time():
    started = []
    workers = [SimpleNamespace(id=number, environment_id=1, is_clocking_out=lambda: False) for number in range(1, 8)]
    scope = SimpleNamespace(environment=contextmanager(lambda environment: (yield)))
    runner = SimpleNamespace(lock=contextmanager(lambda number: (yield)), is_finished=lambda worker, actor: False)
    actions = SimpleNamespace(workers=SimpleNamespace(find=lambda number: number), relaunch=lambda worker, brief, session, actor, move: started.append(worker))
    watch = WorkerWatch(runner, scope, actions)
    watch.watched, watch.cut_off = list(workers), {worker.id for worker in workers}
    watch.tick(1000.0)
    assert len(started) == RESUME_BATCH, "the first look starts one batch"
    watch.tick(1000.0 + RESUME_PACE_SECONDS - 1)
    assert len(started) == RESUME_BATCH, "the next batch waits for its pace"
    watch.tick(1000.0 + RESUME_PACE_SECONDS)
    watch.tick(1000.0 + 2 * RESUME_PACE_SECONDS)
    assert started == list(range(1, 8)) and not watch.watched, "every worker is started in the end, in order"
