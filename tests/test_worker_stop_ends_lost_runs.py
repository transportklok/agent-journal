# Starts real processes, so it is a file of its own that the default run leaves out.
"""Stopping a worker ends every process started as that worker, also a run whose pid the journal no longer holds."""

import os
import subprocess
import time

from journal.features.workers.support.worker_runner import WorkerRunner
from journal.models.worker import Worker
from journal.support.caller import ACTOR
from tests.test_features import app, boot

WORKER = 987654
WAIT_SECONDS = 5.0


def started_as(stamp: str) -> subprocess.Popen:
    return subprocess.Popen(["sh", "-c", "sleep 60 & wait"], env={"PATH": os.environ["PATH"], ACTOR: stamp}, start_new_session=True)


def gone(process: subprocess.Popen) -> bool:
    try:
        process.wait(timeout=WAIT_SECONDS)
    except subprocess.TimeoutExpired:
        return False
    return True


def group_gone(group: int) -> bool:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        try:
            os.killpg(group, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


def test_a_stopped_worker_whose_recorded_pid_is_another_run_has_its_untracked_run_and_children_ended(app):
    lost, other = started_as(f"worker:{WORKER}"), started_as(f"worker:{WORKER}0")
    try:
        time.sleep(0.3)
        app.container.get(WorkerRunner).stop(Worker(id=WORKER, environment_id=1, name="Dr. Snow", pid=0))
        assert gone(lost) and group_gone(lost.pid)
        assert other.poll() is None
    finally:
        for process in (lost, other):
            if process.poll() is None:
                os.killpg(process.pid, 9)
                process.wait()
