import os
import signal
import subprocess
import sys
import time
from pathlib import Path

TERMINATE_SECONDS = 5


class TimedGit:
    """Runs git with a time limit and, when the limit is reached, stops it gracefully so it removes its own index.lock, then removes a lock it still left behind that no process holds."""

    def run(self, argv: list[str], cwd: Path, timeout: float) -> subprocess.CompletedProcess:
        started = time.time()
        process = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="surrogateescape", start_new_session=True)
        try:
            out, err = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as expired:
            self.stopped(process, argv, cwd, timeout, started)
            raise subprocess.TimeoutExpired(argv, timeout) from expired
        return subprocess.CompletedProcess(argv, process.returncode, out, err)

    def stopped(self, process: subprocess.Popen, argv: list[str], cwd: Path, timeout: float, started: float) -> None:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.communicate(timeout=TERMINATE_SECONDS)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
        sys.stderr.write(f"git timed out after {timeout:g} seconds in {cwd}: {' '.join(argv)}\n")
        lock = self.lock(cwd)
        if lock is not None and lock.exists() and lock.stat().st_mtime >= started and not self.held(lock):
            lock.unlink(missing_ok=True)
            sys.stderr.write(f"removed the {lock} the timed-out git left behind\n")

    def lock(self, cwd: Path) -> Path | None:
        found = subprocess.run(["git", "-C", str(cwd), "rev-parse", "--absolute-git-dir"], capture_output=True, encoding="utf-8", errors="surrogateescape", timeout=10)
        return Path(found.stdout.strip()) / "index.lock" if found.returncode == 0 else None

    def held(self, lock: Path) -> bool:
        target = str(lock)
        for fd in Path("/proc").glob("[0-9]*/fd/*"):
            try:
                if os.readlink(fd) == target:
                    return True
            except OSError:
                continue
        return False
