import os
import re
import threading
import time
from contextlib import contextmanager
from types import SimpleNamespace

from journal.db.row_cache import RowCache
from journal.features.workers.jobs.worker_watch import RESUME_BATCH, RESUME_PACE_SECONDS, WorkerWatch
from journal.features.health.jobs.runtime_trim import RuntimeTrim
from journal.support.hook_timings import HookTimings
from tests.test_server import boot, call, server  # noqa: F401


def test_a_hook_line_names_its_stages_and_a_slow_one_the_threads(tmp_path):
    timings = HookTimings(SimpleNamespace(home=tmp_path))
    quick = timings.line("claude", "PreToolUse", 200, 100.000, 100.004, 100.006, 100.020)
    assert re.match(r"\d{4}-\d\d-\d\dT[\d:.]+\+00:00 hook agent=claude type=PreToolUse status=200 total=20ms before_read=4ms wait=2ms handling=14ms$", quick), quick
    with timings.in_flight():
        slow = timings.line("claude", "Stop", 200, 100.0, 100.1, 101.5, 102.0)
    assert slow.endswith("total=2000ms before_read=100ms wait=1400ms handling=500ms SLOW in_flight=1 threads=%d busy=none" % threading.active_count()), slow


def test_a_request_over_a_second_is_logged_with_its_path_and_the_work_running_then(tmp_path, capsys):
    timings = HookTimings(SimpleNamespace(home=tmp_path))
    timings.slow("GET", "/journal/quick", 200, 0.2)
    assert not (tmp_path / "runtime" / "slow-requests.log").exists(), "a quick request writes nothing"
    with timings.busy("merge"), timings.busy("check"):
        timings.slow("POST", "/hooks/claude", 200, 2.5)
    assert timings.busy_names() == "none"
    written = (tmp_path / "runtime" / "slow-requests.log").read_text().splitlines()
    assert len(written) == 1 and "SLOW POST /hooks/claude status=200 total=2500ms" in written[0] and written[0].endswith("busy=check,merge"), written
    assert written[0] in capsys.readouterr().err


def test_the_runtime_trim_removes_old_agent_files_and_unnamed_output_folders(tmp_path):
    runtime = tmp_path / "runtime"
    for folder in ("workers", "outputs/kept", "outputs/orphan", "outputs/fresh"):
        (runtime / folder).mkdir(parents=True)
    (runtime / "workers" / "1.out").write_text("old")
    (runtime / "workers" / "2.out").write_text("new")
    for path in (runtime / "workers" / "1.out", runtime / "outputs" / "kept", runtime / "outputs" / "orphan"):
        os.utime(path, (1000.0, 1000.0))
    outputs = SimpleNamespace(stored_folders=lambda: {str(runtime / "outputs" / "kept")})
    now = time.time()
    RuntimeTrim(SimpleNamespace(home=tmp_path), outputs).tick(now)
    assert not (runtime / "workers" / "1.out").exists() and (runtime / "workers" / "2.out").exists()
    assert (runtime / "outputs" / "kept").exists() and (runtime / "outputs" / "fresh").exists() and not (runtime / "outputs" / "orphan").exists()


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


def test_a_cut_that_splits_a_character_does_not_fail_the_shown_output(tmp_path):
    from journal.features.shell.support.cap import FULL, Cap
    from journal.features.shell.support.output_files import OutputFiles
    from journal.features.shell.support.output_show import OutputShow
    (tmp_path / "0.out").write_text("ééé\nabc\n")
    (tmp_path / "0.cut").write_text("cut -b1-3")
    (tmp_path / "parts").write_text("0\n")
    shown = OutputShow(OutputFiles(tmp_path), Cap(FULL, 1000)).shown(0, "out")
    assert shown.startswith("é\ufffd\nabc"), shown


def test_a_process_list_with_a_cut_character_is_read(monkeypatch):
    import subprocess
    from journal.features.shell.support.process_tree import ProcessTree
    real = subprocess.run
    monkeypatch.setattr(subprocess, "run", lambda command, **options: real(["sh", "-c", "printf '1 0 caf\\303\\n2 1 ok\\n'"], **options))
    assert [row.pid for row in ProcessTree.read().rows] == [1, 2]


def test_no_commit_checkpoints_the_log_and_the_job_moves_it_into_the_database(connection, tmp_path):
    from journal.features.health.jobs.wal_checkpoint import WalCheckpoint
    assert connection.one("PRAGMA wal_autocheckpoint")[0] == 0, "a commit never waits on the disk for a checkpoint"
    connection.execute("CREATE TABLE filler (text TEXT)")
    for _ in range(40):
        with connection.transaction():
            connection.execute("INSERT INTO filler VALUES (?)", ("x" * 200000,))
    log = tmp_path / "journal.db-wal"
    assert log.stat().st_size > 4 * 1024 * 1024, "the log has grown past what an automatic checkpoint would have taken"
    WalCheckpoint(connection).tick(0.0)
    assert connection.one("PRAGMA wal_checkpoint(PASSIVE)")[2] == connection.one("PRAGMA wal_checkpoint(PASSIVE)")[1], "every frame of the log is in the database"
