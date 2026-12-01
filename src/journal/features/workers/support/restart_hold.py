from journal.features.shell.support.shell_runner import RESTART_HOLD
from journal.support.rejection import Rejection


class RestartHold(Rejection):
    """The refusal of a test run the journal would not start because its own restart waits: the worker's tests did not fail, and the clock-out it holds goes on once the journal is back."""

    def __init__(self) -> None:
        super().__init__(RESTART_HOLD)
