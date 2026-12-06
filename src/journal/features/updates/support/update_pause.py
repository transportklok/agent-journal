from dataclasses import dataclass, replace

from journal.support.timeout import Timeout

UPDATE_PAUSE_SECONDS = 900.0
# How long an update may keep the viewer's cover up. Installing and restarting take about a minute; past this the restart waits on
# work that still runs (outputs, busy workers), which can take hours, and the journal keeps working on the old version meanwhile.
# On 6 Dec the cover hung for 25 minutes and then again until the supervisor restarted the journal by hand.
COVER_SECONDS = 300.0


@dataclass(frozen=True)
class UpdatePause:
    """An update under way, as its mark says: the version it moves from and to, the step it is on, when it began and the process that runs it."""

    step_name: str
    target: str
    step: str
    time: float
    pid: int

    def step_pause(self, step: str) -> "UpdatePause":
        return replace(self, step=step)

    def is_stale(self, time: float) -> bool:
        return Timeout.seconds(UPDATE_PAUSE_SECONDS).started(self.time).is_exceeded(time)

    def covers(self, time: float) -> bool:
        return not Timeout.seconds(COVER_SECONDS).started(self.time).is_exceeded(time)

    def is_pending(self, version: str, pid: int, time: float) -> bool:
        return self.target != version and self.pid == pid and not self.is_stale(time)

    def with_process(self, pid: int, time: float, step: str) -> "UpdatePause":
        return replace(self, pid=pid, time=time, step=step)
