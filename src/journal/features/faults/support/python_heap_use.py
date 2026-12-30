from dataclasses import dataclass


@dataclass(frozen=True)
class PythonHeapUse:
    """What Python's own allocator of small objects holds from the system in its arenas, and how much of it live objects use, in KiB."""

    held_kib: int
    used_kib: int
    arenas: int

    def line(self) -> str:
        return f"Python's small-object heap holds {self.held_kib} KiB in {self.arenas} arenas: {self.used_kib} KiB in live objects, {self.held_kib - self.used_kib} KiB free inside it"
