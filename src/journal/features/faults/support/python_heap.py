import os
import re
import sys
import tempfile

from journal.features.faults.support.python_heap_use import PythonHeapUse


class PythonHeap:
    """Python's allocator of small objects, read from the report sys._debugmallocstats writes to the process's stderr; a Python built without it reports nothing."""

    def use(self) -> PythonHeapUse | None:
        report = self.report()
        arenas = re.search(r"^(\d+) arenas \* \d+ bytes/arena\s+=\s+([\d,]+)", report, re.M)
        used = re.search(r"^# bytes in allocated blocks\s+=\s+([\d,]+)", report, re.M)
        if not arenas or not used:
            return None
        return PythonHeapUse(self.number(arenas[2]) // 1024, self.number(used[1]) // 1024, int(arenas[1]))

    @staticmethod
    def number(text: str) -> int:
        return int(text.replace(",", ""))

    @staticmethod
    def report() -> str:
        with tempfile.TemporaryFile() as capture:
            sys.stderr.flush()
            saved = os.dup(2)
            os.dup2(capture.fileno(), 2)
            try:
                sys._debugmallocstats()
            finally:
                os.dup2(saved, 2)
                os.close(saved)
            capture.seek(0)
            return capture.read().decode(errors="replace")
