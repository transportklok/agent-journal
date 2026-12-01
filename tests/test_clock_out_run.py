import threading

from journal.features.workers.support.clock_out_run import ClockOutRun
from journal.features.workers.support.restart_hold import RestartHold
from journal.support.rejection import Rejection


def run_left(error: Exception) -> list[str]:
    """Run a clock-out the command stopped waiting for, ending on the error, and return what was sent back."""
    sent: list[str] = []
    release = threading.Event()

    def clock_out() -> int:
        release.wait(5)
        raise error

    run = ClockOutRun(clock_out, lambda: None, sent.append)
    thread = threading.Thread(target=run.run)
    thread.start()
    assert run.answer(0.05) is None
    release.set()
    thread.join(5)
    return sent


def test_a_continued_clock_out_refused_by_its_tests_is_sent_back() -> None:
    assert run_left(Rejection("your tests did not pass")) == ["your tests did not pass"]


def test_a_continued_clock_out_held_by_a_waiting_restart_is_not_sent_back_but_left_to_the_restart() -> None:
    assert run_left(RestartHold()) == []
