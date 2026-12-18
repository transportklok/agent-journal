import threading
from contextlib import contextmanager
from types import SimpleNamespace

from journal.features.workers.commands.departure_command import SEND_BACK_LIMIT, DepartureCommand
from journal.features.workers.jobs.worker_watch import WorkerWatch
from journal.features.workers.support.clock_out_run import ClockOutRun
from journal.features.workers.support.clock_outs_running import ClockOutsRunning
from journal.models.support.worker_moves import WorkerMoves
from journal.models.worker import Worker
from journal.models.worker_state import WorkerState
from journal.support.rejection import Rejection


def left_run(clock_outs: ClockOutsRunning, worker: int, sent: list[str], cancelled: bool) -> None:
    """Run a clock-out the command stopped waiting for, cancel it or not, and let it end on a refusal."""
    release = threading.Event()

    def clock_out() -> int:
        release.wait(5)
        raise Rejection("your tests did not pass")

    run = ClockOutRun(clock_out, lambda: None, sent.append)
    clock_outs.workers[worker] = run
    thread = threading.Thread(target=run.run)
    thread.start()
    assert run.answer(0.05) is None
    if cancelled:
        clock_outs.cancel(worker)
    release.set()
    thread.join(5)


def test_a_clock_out_of_a_stopped_worker_is_not_sent_back_when_it_ends():
    sent: list[str] = []
    left_run(ClockOutsRunning(), 7, sent, cancelled=True)
    assert sent == []


def test_a_clock_out_nobody_cancelled_is_still_sent_back():
    sent: list[str] = []
    left_run(ClockOutsRunning(), 7, sent, cancelled=False)
    assert sent == ["your tests did not pass"]


def test_cancelling_a_worker_with_no_clock_out_does_nothing():
    ClockOutsRunning().cancel(99)


def departure(worker: Worker) -> tuple[DepartureCommand, list, list]:
    redone, saved = [], []
    command = object.__new__(DepartureCommand)
    command.tasks = SimpleNamespace(holder_task_ids=lambda ref: (5,))
    command.workers = SimpleNamespace(find=lambda number: worker, save=lambda row, actor: saved.append(row))
    command.actions = SimpleNamespace(redo=lambda number, brief, actor: redone.append(brief))
    command.time_source = SimpleNamespace(seconds=lambda: 100.0)
    return command, redone, saved


def worker_with(*steps: str, **values) -> Worker:
    return Worker(id=3, environment_id=1, name="Mr. Watt", brief="b", moves=WorkerMoves(tuple((word, float(at)) for at, word in enumerate(steps))), **values)


def test_a_stopped_worker_is_never_sent_back():
    command, redone, saved = departure(worker_with("dispatched", state=WorkerState.STOPPED, adopted=True))
    command.sent_back(3, "tests failed")
    assert redone == [] and saved == []


def test_a_retired_worker_is_never_sent_back():
    command, redone, saved = departure(worker_with("dispatched", adopted=True))
    command.sent_back(3, "tests failed")
    assert redone == [] and saved == []


def test_a_working_worker_is_sent_back_below_the_limit():
    command, redone, saved = departure(worker_with("dispatched", *["sent back"] * (SEND_BACK_LIMIT - 1)))
    command.sent_back(3, "tests failed")
    assert len(redone) == 1 and saved == []


def test_a_worker_sent_back_the_limit_in_a_row_ends_unfinished_for_its_agent_instead_of_being_sent_again():
    command, redone, saved = departure(worker_with("dispatched", *["sent back"] * SEND_BACK_LIMIT))
    command.sent_back(3, "tests failed")
    assert redone == [] and [row.state for row in saved] == [WorkerState.UNFINISHED] and "tests failed" in saved[0].run_end


def test_a_delivery_or_a_new_job_starts_the_send_back_count_again():
    assert worker_with("dispatched", "sent back", "sent back", "clocked out", "sent back").send_backs() == 1
    assert worker_with("dispatched", "sent back", "sent back", "sent a job").send_backs() == 0


def watched(worker: SimpleNamespace) -> set[int]:
    runner = SimpleNamespace(is_running=lambda pid: False, outputs=lambda w: (None,))
    scope = SimpleNamespace(environment=contextmanager(lambda environment: (yield)))
    watch = WorkerWatch(runner, scope, SimpleNamespace())
    watch.add(worker)
    return watch.cut_off


def test_a_restart_starts_a_clocking_out_worker_again_but_never_a_stopped_one():
    clocking = worker_with("dispatched", state=WorkerState.CLOCKING_OUT)
    stopped = worker_with("dispatched", state=WorkerState.STOPPED, adopted=True)
    assert watched(clocking) == {3}
    assert watched(stopped) == set()
    stopped_clocking = worker_with("dispatched", state=WorkerState.CLOCKING_OUT, adopted=True)
    assert watched(stopped_clocking) == set()


def test_a_clock_out_nudge_restart_does_not_start_the_send_back_count_again():
    assert worker_with("dispatched", "sent back", "told its clock-out has not stood", "sent back", "told its clock-out has not stood").send_backs() == 2
    command, redone, saved = departure(worker_with("dispatched", *["sent back", "told its clock-out has not stood"] * SEND_BACK_LIMIT))
    command.sent_back(3, "tests failed")
    assert redone == [] and [row.state for row in saved] == [WorkerState.UNFINISHED]
