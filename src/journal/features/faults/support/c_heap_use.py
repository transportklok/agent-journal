from dataclasses import dataclass


@dataclass(frozen=True)
class CHeapUse:
    """What glibc's malloc holds from the system, how much of it is in use and how much lies free inside it, in KiB, and over how many arenas."""

    held_kib: int
    used_kib: int
    free_kib: int
    arenas: int

    def line(self) -> str:
        return f"the C heap holds {self.held_kib} KiB: {self.used_kib} KiB in use, {self.free_kib} KiB free inside it, in {self.arenas} arenas"
