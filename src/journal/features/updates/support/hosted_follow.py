import os
from pathlib import Path

# the script a hosted journal's container runs beside the server: it alone restarts that server on new code
FOLLOW_SCRIPT = Path("/usr/local/lib/journal-follow.py")
# the CronJob that builds the followed branch into the image the container starts from, and how often it does
BUILD_JOB = "ci/follow-journal-fork"
BUILD_EVERY_MINUTES = 10


class HostedFollow:
    """The follow route of a journal hosted in a container, journal-follow.py, read with the settings the container gives it."""

    def __init__(self) -> None:
        self.script = FOLLOW_SCRIPT

    def is_on(self) -> bool:
        return self.script.is_file() and os.environ.get("FOLLOW_FORK", "1") != "0"

    def restart_line(self, running: str) -> str:
        repository, branch = os.environ.get("FOLLOW_REPOSITORY", "transportklok/agent-journal"), os.environ.get("FOLLOW_BRANCH", "main")
        look_minutes = int(os.environ.get("FOLLOW_POLL_SECONDS", "300")) // 60
        latest_minutes = int(os.environ.get("FOLLOW_BUILD_MINUTES", "3")) + int(os.environ.get("FOLLOW_QUIET_WAIT_MINUTES", "60"))
        return (f"this journal is hosted in a container, where no supervisor restarts it, so the server keeps running {running} until {self.script.name} restarts the container "
                f"on the image of {repository} {branch}, which the {BUILD_JOB} CronJob builds every {BUILD_EVERY_MINUTES} minutes. "
                f"It looks every {look_minutes} minutes and restarts at the first moment no worker is at work, at the latest {latest_minutes} minutes after the newest commit reached {branch}")
