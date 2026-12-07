import os
import shutil
import subprocess
from pathlib import Path

from journal.support.rejection import Rejection

DOCKER_SECONDS = 30
MOUNTS_FORMAT = "{{.Name}}{{range .Mounts}}\t{{.Source}}{{end}}"


class FolderUsers:
    """What still uses a folder on this machine: a process working in it, and a running Docker container that mounts it or a folder inside it."""

    def users(self, folder: Path) -> list[str]:
        return self.processes(folder.resolve()) + self.containers(folder.resolve())

    def processes(self, folder: Path) -> list[str]:
        """Each process whose working folder is the folder or inside it; a process this user may not read, or one already gone, is passed over."""
        users = []
        for entry in Path("/proc").glob("[0-9]*"):
            try:
                working = Path(os.readlink(entry / "cwd"))
            except OSError:
                continue
            if working.is_relative_to(folder):
                users.append(f"process {entry.name}")
        return users

    def containers(self, folder: Path) -> list[str]:
        """Each running container mounting the folder or a folder inside it; none on a machine without Docker."""
        if shutil.which("docker") is None:
            return []
        ids = self.docker("ps", "-q").split()
        if not ids:
            return []
        lines = [line.split("\t") for line in self.docker("inspect", "--format", MOUNTS_FORMAT, *ids).splitlines()]
        return [f"container {name.lstrip('/')}" for name, *sources in lines if any(Path(source).is_relative_to(folder) for source in sources)]

    @staticmethod
    def docker(*argv: str) -> str:
        outcome = subprocess.run(["docker", *argv], capture_output=True, text=True, timeout=DOCKER_SECONDS)
        if outcome.returncode != 0:
            raise Rejection(f"docker {argv[0]} failed ({outcome.stderr.strip()}), so it is unknown whether a container mounts the worktree, and it stays")
        return outcome.stdout
