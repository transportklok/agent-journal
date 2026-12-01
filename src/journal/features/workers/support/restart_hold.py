from journal.support.rejection import Rejection

RESTART_HOLD = "the journal restarts once the commands running now end, and this one would be cut off by it: run it again once the journal is back, in a minute or two"


class RestartHold(Rejection):
    """The refusal of a test run the journal would not start because its own restart waits: the worker's tests did not fail, and the clock-out it holds goes on once the journal is back."""

    def __init__(self) -> None:
        super().__init__(RESTART_HOLD)
