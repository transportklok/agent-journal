from dataclasses import dataclass


@dataclass(frozen=True)
class RowCacheUse:
    """How many reads the row cache keeps, how many rows they hold and about how much memory those rows and their fields take, in KiB."""

    reads: int
    rows: int
    kib: int

    def line(self) -> str:
        return f"the row cache keeps {self.reads} reads of {self.rows} rows, about {self.kib} KiB"
