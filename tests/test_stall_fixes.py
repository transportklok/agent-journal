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
from journal.support.request_lanes import RequestLanes
from tests.test_server import boot, call, server  # noqa: F401


def test_a_hook_line_names_its_stages_and_a_slow_one_the_threads(tmp_path):
    timings = HookTimings(SimpleNamespace(home=tmp_path), RequestLanes())
    quick = timings.line("claude", "PreToolUse", 200, 100.000, 100.004, 100.006, 100.020)
    assert re.match(r"\d{4}-\d\d-\d\dT[\d:.]+\+00:00 hook agent=claude type=PreToolUse status=200 total=20ms before_read=4ms wait=2ms handling=14ms$", quick), quick
    with timings.lanes.hook():
        slow = timings.line("claude", "Stop", 200, 100.0, 100.1, 101.5, 102.0)
    assert slow.endswith("total=2000ms before_read=100ms wait=1400ms handling=500ms SLOW in_flight=1 threads=%d busy=none" % threading.active_count()), slow


def test_a_request_over_a_second_is_logged_with_its_path_and_the_work_running_then(tmp_path, capsys):
    timings = HookTimings(SimpleNamespace(home=tmp_path), RequestLanes())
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


def test_an_ended_output_stops_its_reader_until_its_row_changes_and_a_running_one_is_read_every_second(tmp_path):
    from contextlib import nullcontext
    from dataclasses import replace
    from datetime import datetime, timezone
    from journal.features.shell.jobs.watch_refresh import WatchRefresh
    from journal.features.shell.support.output_view import OutputView
    from journal.models.command_output import CommandOutput
    stamp = datetime(2026, 12, 3, 20, 0, tzinfo=timezone.utc)
    running = CommandOutput(id=1, environment_id=1, folder=str(tmp_path / "running"), moved=True, is_watched=True, watch_reader="output", created_at=stamp, updated_at=stamp)
    ended = CommandOutput(id=2, environment_id=1, folder=str(tmp_path / "ended"), moved=True, ended=True, is_watched=True, watch_reader="output", created_at=stamp, updated_at=stamp)
    carded, read = [running, ended], []

    def view(output):
        read.append(output.row_id)
        return OutputView.unmeasured(output.row_id, (), "")
    refresh = WatchRefresh(SimpleNamespace(all_carded=lambda: list(carded)), SimpleNamespace(view=view), SimpleNamespace(card_view=lambda output: OutputView.unmeasured(output.row_id, (), "")),
                           SimpleNamespace(announce=lambda moment: None), SimpleNamespace(environment=lambda _: nullcontext()),
                           SimpleNamespace(seen=lambda *_: None, is_long_complete=lambda *_: False), None, SimpleNamespace(sampled=lambda *_: None), None)
    for second in range(3):
        refresh.tick(float(second))
    assert read == [1, 2, 1, 1], "the ended output is read once for its last card, the running one every second"
    carded[1] = replace(ended, updated_at=datetime(2026, 12, 3, 20, 1, tzinfo=timezone.utc))
    refresh.tick(3.0)
    assert read[-2:] == [1, 2], "a change to the ended output's row, a new reader, reads it once more"
    carded.pop()
    refresh.tick(4.0)
    assert refresh.settled == set(), "an output no longer carded is forgotten"


def test_a_transaction_holding_the_write_lock_over_a_second_is_logged_with_its_caller(tmp_path, monkeypatch, capsys):
    from journal.config import Config
    from journal.db.connection import Connection
    from journal.support.large_reads import LargeReads
    from journal.support.masks import Masks
    from journal.support.query_times import QueryTimes
    from journal.support.secret_values import SecretValues
    from journal.support.stage_times import StageTimes
    import journal.support.slow_transactions as slow_transactions
    connection = Connection(tmp_path / "journal.db", Masks(SecretValues(Config(tmp_path))), StageTimes(), QueryTimes(), LargeReads())

    def quick_write():
        with connection.transaction():
            connection.execute("CREATE TABLE quick (x)")

    def held_write():
        with connection.transaction():
            connection.execute("CREATE TABLE held (x)")
    monkeypatch.setattr(slow_transactions, "SLOW_SECONDS", 60.0)
    quick_write()
    assert not (tmp_path / "runtime" / "slow-transactions.log").exists(), "a transaction under the limit writes nothing"
    monkeypatch.setattr(slow_transactions, "SLOW_SECONDS", -1.0)
    held_write()
    written = (tmp_path / "runtime" / "slow-transactions.log").read_text().splitlines()
    assert len(written) == 1 and " SLOW transaction held=" in written[0] and " waited=" in written[0], written
    assert written[0].endswith("held_write") and "tests/test_stall_fixes.py:" in written[0], "the line names the code that held the lock, past the write funnel"
    assert written[0] in capsys.readouterr().err
    connection.close()


def test_a_transaction_that_waited_over_a_second_for_the_write_lock_names_who_held_it(tmp_path, monkeypatch):
    from journal.support.slow_transactions import SlowTransactions
    import journal.support.slow_transactions as slow_transactions
    slow = SlowTransactions(tmp_path / "runtime")
    monkeypatch.setattr(slow_transactions, "SLOW_SECONDS", 1.0)
    slow.holding()
    assert "test_a_transaction_that_waited" in slow.holder
    blocked_by = slow.holder
    slow.released()
    assert slow.holder == ""
    slow.held(0.05, 0.05, blocked_by)
    assert not (tmp_path / "runtime" / "slow-transactions.log").exists(), "a quick wait and hold writes nothing"
    slow.held(1.5, 0.01, blocked_by)
    written = (tmp_path / "runtime" / "slow-transactions.log").read_text().splitlines()
    assert len(written) == 1 and "waited=1500ms" in written[0] and f"blocked_by={blocked_by}" in written[0], written


def test_a_check_starts_its_process_outside_the_write_lock(app, monkeypatch):
    from journal.db.connection import Connection
    from journal.features.checks.support.check_runner import CheckRunner
    from journal.repositories.checks import Checks
    from journal.support.actor import Actor
    from journal.support.caller import Caller
    checks, runner, connection = app.container.get(Checks), app.container.get(CheckRunner), app.container.get(Connection)
    app.console().run(["check", "create", "Quick", "--command", "true"], Caller.user("main"))
    held, launched = [], CheckRunner.launched
    monkeypatch.setattr(CheckRunner, "launched", lambda self, check, report: held.append(connection._writing._is_owned()) or launched(self, check, report))
    check = checks.find(1)
    runner.start(check, Actor.system())
    assert held == [False], "the check's process is started while no write is held, so no hook waits on it"
    for thread in [thread for thread in threading.enumerate() if thread.name == "check-1"]:
        thread.join(5)
    assert checks.find(1).verdict() == "passed"


def test_a_row_event_saved_inside_a_wider_transaction_reaches_the_agents_once_it_commits_and_never_if_it_rolls_back(app, monkeypatch):
    from journal.db.connection import Connection
    from journal.engine.row_event_delivery import RowEventDelivery
    from journal.events.rows.check_run_changed import CheckRunChanged
    from journal.models.check import Check
    from journal.repositories.checks import Checks
    from journal.support.actor import Actor
    checks, connection = app.container.get(Checks), app.container.get(Connection)
    check = checks.save(Check(title="Held", command="true"), Actor.system())
    heard, delivered = [], RowEventDelivery.handle
    monkeypatch.setattr(RowEventDelivery, "handle", lambda self, event: heard.append((type(event), connection._writing._is_owned())) or delivered(self, event))
    with checks.writing():
        checks.rewritten(checks.find(check.row_id), Actor.system(), lambda row: row.started(1.0, 0))
        assert heard == [], "no agent is asked while the write that names the event still holds the lock"
    assert heard == [(CheckRunChanged, False)], "the agents hear the started run once the outer transaction commits, the lock let go"
    heard.clear()
    try:
        with checks.writing():
            checks.rewritten(checks.find(check.row_id), Actor.system(), lambda row: row.started(2.0, 0))
            raise RuntimeError("rolled back")
    except RuntimeError:
        pass
    assert heard == [], "a write rolled back tells no agent of a run that never was"


def test_a_done_or_cancelled_task_deletes_the_check_its_block_made_and_a_new_gate_runs_every_ten_minutes(app):
    from journal.features.tasks.support.waits import GATE_MINUTES
    from journal.repositories.checks import Checks
    from journal.support.caller import Caller
    console, checks, user = app.console(), app.container.get(Checks), Caller.user("main")
    for title in ("Done", "Dropped"):
        console.run(["task", "create", title], user)
    console.run(["task", "block", "1", "--until", "false"], user)
    console.run(["task", "block", "2", "--until", "false"], user)
    gates = [check for check in checks.rows() if check.wait_target]
    assert [check.interval for check in gates] == [GATE_MINUTES, GATE_MINUTES] and GATE_MINUTES == 10, "a gate named without --every runs every ten minutes"
    assert console.run(["task", "complete", "1"], user).code == 0
    assert console.run(["task", "cancel", "2", "--why", "not needed"], user).code == 0
    assert [check for check in checks.rows() if check.wait_target] == [], "neither closed task keeps a gate running"


def test_a_sessions_end_stops_its_background_commands_and_ends_its_watches(app, tmp_path):
    import signal
    import subprocess
    from journal.events.agent.session_ended import SessionEnded
    from journal.features.shell.listeners.session_outputs_end import SessionOutputsEnd
    from journal.models.agent import Agent
    from journal.models.command_output import CommandOutput
    from journal.repositories.command_outputs import CommandOutputs
    from journal.repositories.scope import Scope
    from journal.support.actor import Actor
    from journal.support.process_check import ProcessCheck
    outputs = app.container.get(CommandOutputs)
    folder = tmp_path / "run"
    folder.mkdir()
    (folder / "parts").write_text("R\n")
    process = subprocess.Popen(["sleep", "30"], start_new_session=True)
    (folder / "pid").write_text(str(process.pid))
    with app.container.get(Scope).environment(1):
        running = outputs.save(CommandOutput(environment_id=1, session="gone", folder=str(folder), moved=True, is_watched=True, watch_reader="output"), Actor.system())
        ended = outputs.save(CommandOutput(environment_id=1, session="gone", folder=str(tmp_path / "ended"), moved=True, ended=True, is_watched=True), Actor.system())
        other = outputs.save(CommandOutput(environment_id=1, session="alive", folder=str(tmp_path / "other"), moved=True, is_watched=True), Actor.system())
        SessionOutputsEnd(outputs).handle(SessionEnded(agent=Agent(environment_id=1, session="gone", provider="claude"), session="gone", environment_id=1))
        process.wait(5)
        assert process.returncode == -signal.SIGKILL and not ProcessCheck.is_running(process.pid), "the ended session's background command is stopped"
        assert "the session that started it ended" in (folder / "0.out").read_text()
        assert (outputs.find(running.row_id).is_watched, outputs.find(ended.row_id).is_watched, outputs.find(other.row_id).is_watched) == (False, False, True), "its watches end, another session's stay"


def test_the_server_listens_with_a_backlog_for_a_burst_of_hook_calls():
    from journal.http.threading_server import ThreadingServer

    assert ThreadingServer.request_queue_size >= 128


def test_a_connection_error_and_a_slow_accept_leave_a_line(tmp_path, capsys):
    timings = HookTimings(SimpleNamespace(home=tmp_path), RequestLanes())
    timings.accept_wait(0.01)
    assert capsys.readouterr().err == ""
    timings.accept_wait(0.5)
    timings.connection_error(("127.0.0.1", 5000), ConnectionResetError("reset"))
    lines = capsys.readouterr().err.splitlines()
    assert "SLOW_ACCEPT wait=500ms" in lines[0] and "CONNECTION_ERROR client=('127.0.0.1', 5000) fault=ConnectionResetError: reset" in lines[1], lines


def test_the_load_measure_lays_only_its_changes_on_the_row_as_it_is_now():
    from dataclasses import replace
    from journal.features.workers.support.load_meter import LoadMeter
    from journal.models.agent import Agent
    base = Agent(environment_id=1, session="s1", provider="claude", thinking_at=1.0)
    measured = replace(base, state="busy", band_changed_at=5.0)
    current = replace(base, thinking_at=9.0)
    carried = LoadMeter.carried(object.__new__(LoadMeter), current, base, measured)
    assert carried.state == "busy" and carried.band_changed_at == 5.0, "what the measuring changed is carried"
    assert carried.thinking_at == 9.0, "what changed meanwhile in the row is kept"


def test_the_stage_times_of_many_ticks_hold_flat_memory_until_the_developer_numbers_take_them(tmp_path):
    import tracemalloc
    from journal.config import Config
    from journal.db.connection import Connection
    from journal.support.large_reads import LargeReads
    from journal.support.masks import Masks
    from journal.support.query_times import QueryTimes
    from journal.support.secret_values import SecretValues
    from journal.support.stage_times import StageTimes
    stages = StageTimes()
    connection = Connection(tmp_path / "journal.db", Masks(SecretValues(Config(tmp_path))), stages, QueryTimes(), LargeReads())
    with connection.transaction():
        connection.execute("CREATE TABLE beats (x)")

    def ticks(count: int) -> None:
        for beat in range(count):
            with connection.transaction():
                connection.execute("INSERT INTO beats VALUES (?)", (beat,))
                connection.changed("beats")
            connection.cached(("beats",), "SELECT count(*) AS n FROM beats", (), lambda rows: [rows[0]["n"]])
    ticks(200)
    tracemalloc.start()
    before = tracemalloc.take_snapshot()
    ticks(5000)
    grown = sum(stat.size_diff for stat in tracemalloc.take_snapshot().compare_to(before, "filename") if stat.traceback[0].filename.endswith("stage_times.py") or stat.traceback[0].filename.endswith("stage_total.py"))
    tracemalloc.stop()
    assert grown < 4096, f"five thousand ticks of reads and writes grew the stage times by {grown} bytes"
    totals = {total.stage: total for total in stages.drained()}
    assert totals["read beats"].count == 5200 and totals["write"].count == 5201 and totals["write lock wait"].count == 5201, totals
    assert stages.drained() == [], "the developer numbers take what was held, and nothing is kept after"
    connection.close()
