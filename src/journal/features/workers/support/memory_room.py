from dataclasses import dataclass

from journal.features.workers.support.machine_load import MachineLoad


@dataclass(frozen=True)
class MemoryRoom:
    """The room the machine's memory leaves the journal's own work: under the floor at most one test run goes at a time and no
    worker is sent, under half the floor no new test run starts, so the journal itself steps back before the machine runs out (on
    3 Dec the host stood at 99% memory pressure while 55 workers and their test stacks ran); 0 free megabytes is unknown and
    holds nothing."""

    free_megabytes: int
    floor_megabytes: int

    @classmethod
    def read(cls, floor_megabytes: int) -> "MemoryRoom":
        return cls(MachineLoad.meminfo_free(), floor_megabytes)

    def is_short(self) -> bool:
        return 0 < self.free_megabytes < self.floor_megabytes

    def test_runs(self, budget: int) -> int:
        if not self.is_short():
            return budget
        return 0 if self.free_megabytes < self.floor_megabytes // 2 else min(budget, 1)

    def refusal(self) -> str:
        return (f"the machine has {self.free_megabytes} MB of memory free, under the journal's floor of {self.floor_megabytes} MB: "
                "no worker is sent until it frees; stop idle Docker stacks (journal output, docker ps) to free it")
