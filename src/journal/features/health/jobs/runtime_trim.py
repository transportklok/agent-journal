import shutil
from pathlib import Path

from journal.config import Config
from journal.engine.job import Job
from journal.repositories.command_outputs import CommandOutputs

# the runtime folders that get a file or three for every worker, verifier and reviewer the journal ever sent
AGENT_FOLDERS = ("workers", "verifiers", "reviewers")
AGENT_FILE_DAYS = 7
# an output folder no row names is left over from a row removed without it, and goes once it is this old
ORPHAN_OUTPUT_HOURS = 24


class RuntimeTrim(Job):
    """Every hour the runtime folder is kept small: the files of agents that ended more than a week ago, and the output folders no output row names any more, are removed, so nothing that scans it grows with the journal's age."""

    interval_seconds = 3600.0

    def __init__(self, config: Config, outputs: CommandOutputs) -> None:
        self.runtime, self.outputs = config.home / "runtime", outputs

    def tick(self, time: float) -> None:
        for name in AGENT_FOLDERS:
            self.old_files(self.runtime / name, time - AGENT_FILE_DAYS * 86400)
        self.orphan_outputs(time - ORPHAN_OUTPUT_HOURS * 3600)

    def old_files(self, folder: Path, before: float) -> None:
        for path in folder.glob("*") if folder.is_dir() else ():
            if path.is_file() and path.stat().st_mtime < before:
                path.unlink(missing_ok=True)

    def orphan_outputs(self, before: float) -> None:
        folder = self.runtime / "outputs"
        stored = self.outputs.stored_folders()
        for path in folder.glob("*") if folder.is_dir() else ():
            if str(path) not in stored and path.is_dir() and path.stat().st_mtime < before:
                shutil.rmtree(path, ignore_errors=True)
