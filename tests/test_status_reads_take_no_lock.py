import re
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "src" / "journal"
READERS = [
    "features/edits/support/file_modification_tracker.py",
    "features/git/support/git_data_reader.py",
    "features/workers/support/worker_branch.py",
    "support/workspace_worktree.py",
    "support/worktree.py",
]


class StatusReadsTakeNoLockTest(unittest.TestCase):
    """Every status read of a checkout the journal watches skips the optional index lock."""

    def test_every_status_read_passes_no_optional_locks(self) -> None:
        for reader in READERS:
            for number, line in enumerate((SOURCE / reader).read_text().splitlines(), 1):
                if re.search(r'"status"', line):
                    self.assertIn("--no-optional-locks", line, f"{reader}:{number}")


if __name__ == "__main__":
    unittest.main()
