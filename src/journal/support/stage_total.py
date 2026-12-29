from dataclasses import dataclass


@dataclass(frozen=True)
class StageTotal:
    """One stage's times since the last drain: how many, their total and slowest milliseconds."""

    stage: str
    count: int
    total_ms: int
    slowest_ms: int

    def added(self, ms: int) -> "StageTotal":
        return StageTotal(self.stage, self.count + 1, self.total_ms + ms, max(self.slowest_ms, ms))
