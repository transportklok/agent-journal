from datetime import datetime, timedelta, timezone

from journal.models.check import Check

RAN = datetime(2026, 12, 1, 20, 57, tzinfo=timezone.utc)


def test_a_quick_check_runs_on_its_interval():
    check = Check(command="test -f x", interval=2, last_passed=False, last_run_at=RAN, last_duration=1.5)
    assert not check.needs_run(RAN + timedelta(minutes=1))
    assert check.needs_run(RAN + timedelta(minutes=2))


def test_a_check_that_takes_longer_than_a_tenth_of_its_interval_waits_ten_times_its_last_run():
    check = Check(command="scripts/checks/run 1720", interval=2, last_passed=False, last_run_at=RAN, last_duration=184.6)
    assert not check.needs_run(RAN + timedelta(minutes=30))
    assert check.needs_run(RAN + timedelta(minutes=31))
