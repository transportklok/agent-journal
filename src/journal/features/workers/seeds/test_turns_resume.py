from journal.features.seed import Seed
from journal.features.workers.support.test_turns import TestTurns


class TestTurnsResume(Seed):
    """At boot the test turns the restart took the callers of are ended as lost, a turn whose run still goes left to end."""

    __test__ = False

    def __init__(self, turns: TestTurns) -> None:
        self.turns = turns

    def run(self) -> None:
        self.turns.resume()
