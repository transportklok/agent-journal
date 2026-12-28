import re
import subprocess
from pathlib import Path

from journal.features.workers.workers_options import WorkersOptions
from journal.repositories.setting_rows import SettingRows

CARRY_REF = "refs/journal/carry"
TASK_SUBJECT = re.compile(r"Task (\d+):")
SAVED_REF = "refs/journal/saved/carry"
SETTLED_NOTES = "refs/notes/journal/settled"
REMOTE = "origin"
ZERO = "0" * 40
GIT_TIMEOUT_SECONDS = 30
FETCH_TIMEOUT_SECONDS = 120


class CarryBranch:
    """The ref a worker's merge moves forward instead of the checkout's branch while carry merges are on, for a plugin to deliver to origin: it takes in what origin's branch merged, and the checkout's branch only ever fast-forwards to origin's, so it is never ahead of it."""

    def __init__(self, settings: SettingRows) -> None:
        self.settings = settings

    def is_on(self) -> bool:
        return bool(self.settings.option(WorkersOptions.CARRY_MERGES))

    def target(self, checkout: Path) -> str:
        """The ref a worker's commits are compared with and merged into: the carry ref while carry merges are on, else the checkout's HEAD."""
        if not self.is_on():
            return "HEAD"
        ref = self.ref(checkout)
        if not self.is_commit(checkout, ref):
            self.started(checkout, ref)
        return ref

    def ref(self, checkout: Path) -> str:
        return f"{CARRY_REF}/{self.git('rev-parse', '--abbrev-ref', 'HEAD', cwd=checkout).stdout.strip()}"

    def refreshed(self, checkout: Path, attempts: int = 3) -> str:
        """Fast-forward the checkout's branch to origin's and bring the carry ref up to what origin's branch merged, or say why it could not: origin's branch cannot be fetched, or the carry-only commits that keep it from origin."""
        if not self.is_on():
            return ""
        ref = self.ref(checkout)
        remote, unfetched = self.fetch(checkout)
        before = self.rev(checkout, ref)
        if before == ZERO:
            self.moved(checkout, ref, remote or "HEAD", f"start the carry branch at {remote or 'HEAD'}", old=ZERO)
        if not remote:
            return unfetched
        if self.is_ancestor(checkout, "HEAD", remote):
            self.git("merge", "--ff-only", "-q", remote, cwd=checkout)
        if self.is_ancestor(checkout, remote, ref):
            return ""
        if self.is_ancestor(checkout, ref, remote):
            if self.moved(checkout, ref, remote, f"fast-forward to {remote}", old=self.rev(checkout, ref)).returncode != 0 and attempts > 1:
                return self.refreshed(checkout, attempts - 1)
            return ""
        if self.holds_settled(checkout, ref, remote) and not self.unshipped(checkout, ref, remote):
            return self.diverged(checkout, ref, remote)
        if self.origin_merged(checkout, ref, remote):
            return ""
        if attempts > 1 and self.rev(checkout, ref) != before:
            return self.refreshed(checkout, attempts - 1)
        return self.diverged(checkout, ref, remote)

    def fetched(self, checkout: Path) -> str:
        """Origin's copy of the checkout's branch, fetched now, or empty when there is no origin or it cannot be fetched."""
        return self.fetch(checkout)[0]

    def fetch(self, checkout: Path) -> tuple[str, str]:
        """Origin's copy of the checkout's branch, fetched now, and why it could not be fetched; both empty for a checkout with no origin."""
        try:
            return self.remote(checkout), ""
        except subprocess.CalledProcessError as failure:
            return "", f"cannot fetch {self.tracked(checkout)}: {((failure.stderr or '').strip().splitlines() or [f'git fetch exited {failure.returncode}'])[-1]}"
        except subprocess.TimeoutExpired:
            return "", f"cannot fetch {self.tracked(checkout)}: no answer in {FETCH_TIMEOUT_SECONDS} seconds"

    def tracked(self, checkout: Path) -> str:
        """origin/<branch> of the checkout's branch."""
        return self.origin(checkout).removeprefix("refs/remotes/")

    def started(self, checkout: Path, ref: str) -> None:
        """Create a missing carry ref at origin's copy of the checkout's branch, else at its HEAD."""
        start = self.fetched(checkout) or "HEAD"
        self.moved(checkout, ref, start, f"start the carry branch at {start}")

    def settle(self, checkout: Path, commit: str, reason: str) -> str:
        """Record a carry-only commit as superseded, so it never keeps the carry ref from origin, with the reason kept as its note under the settled notes; or say why it could not."""
        if not self.is_commit(checkout, commit):
            return f"{commit} is no commit of {checkout}"
        noted = self.git("notes", f"--ref={SETTLED_NOTES}", "add", "-f", "-m", reason, commit, cwd=checkout)
        return "" if noted.returncode == 0 else (noted.stderr.strip().splitlines() or [f"git refused to settle {commit}"])[-1]

    def holds_settled(self, checkout: Path, ref: str, remote: str) -> bool:
        """Whether a commit of ref beyond remote is settled, so the carry ref moves to origin rather than take it in and keep it."""
        return not self.settled_commits(checkout).isdisjoint(self.git("rev-list", f"{remote}..{ref}", cwd=checkout).stdout.split())

    def settled_commits(self, checkout: Path) -> frozenset[str]:
        """The full shas of the commits recorded as superseded."""
        return frozenset(line.split()[1] for line in self.git("notes", f"--ref={SETTLED_NOTES}", "list", cwd=checkout).stdout.splitlines())

    def holds(self, checkout: Path, commit: str) -> bool:
        """Whether commit lies on the checkout's line: its HEAD, the ref its work merges into or origin's copy of its branch, any of which may run ahead of the others."""
        return any(self.is_ancestor(checkout, commit, line) for line in dict.fromkeys(("HEAD", self.target(checkout), self.origin(checkout))))

    def origin(self, checkout: Path) -> str:
        """origin's copy of the checkout's branch as last fetched."""
        return f"refs/remotes/{REMOTE}/{self.git('rev-parse', '--abbrev-ref', 'HEAD', cwd=checkout).stdout.strip()}"

    def remote(self, checkout: Path) -> str:
        """Origin's copy of the checkout's branch, fetched now, or empty for a checkout with no origin."""
        if self.git("remote", "get-url", REMOTE, cwd=checkout).returncode != 0:
            return ""
        branch = self.git("rev-parse", "--abbrev-ref", "HEAD", cwd=checkout).stdout.strip()
        remote = f"refs/remotes/{REMOTE}/{branch}"
        # the refspec is named: a checkout cloned with one branch updates no remote-tracking ref of any other, and on 9 Dec the
        # bases of feature/payroll-framework-v2 were cut 573 commits behind origin's
        subprocess.run(["git", "fetch", "-q", REMOTE, f"+refs/heads/{branch}:{remote}"], cwd=checkout, capture_output=True, text=True, timeout=FETCH_TIMEOUT_SECONDS, check=True)
        return remote

    def origin_merged(self, checkout: Path, ref: str, remote: str) -> bool:
        """Merge origin's branch into the carry ref without a worktree; a conflict, or a carry ref that moved meanwhile, leaves it where it was."""
        old = self.rev(checkout, ref)
        tree = self.git("merge-tree", "--write-tree", ref, remote, cwd=checkout)
        if tree.returncode != 0:
            return False
        commit = self.git("commit-tree", tree.stdout.split()[0], "-p", ref, "-p", remote, "-m", f"Take in what {remote} merged", cwd=checkout)
        return commit.returncode == 0 and self.moved(checkout, ref, commit.stdout.strip(), f"take in {remote}", old=old).returncode == 0

    def diverged(self, checkout: Path, ref: str, remote: str) -> str:
        """Move a carry ref that cannot merge origin's branch to origin's tip when origin holds every carry-only patch, its old tip kept under the saved refs; else name the carry-only commits origin lacks."""
        unshipped = self.unshipped(checkout, ref, remote)
        if unshipped:
            clashing = self.conflicts(checkout, ref, remote)
            both = f" (both change {', '.join(clashing)})" if clashing else ""
            return f"{ref}, which cannot take in {remote}{both} and holds commits origin lacks: {'; '.join(unshipped)}; workers are rebased onto {remote} meanwhile; deliver each, or settle each that origin holds in another form with journal carry settle"
        tip = self.git("rev-parse", ref, cwd=checkout).stdout.strip()
        self.moved(checkout, f"{SAVED_REF}/{ref.removeprefix(CARRY_REF + '/')}/{tip}", tip, f"keep {ref} before it moves to {remote}")
        moved = self.git("update-ref", "--create-reflog", "-m", f"move to {remote}, which holds every carry-only patch", ref, remote, tip, cwd=checkout)
        return "" if moved.returncode == 0 else f"{ref}, which moved while it was being moved to {remote}"

    def conflicts(self, checkout: Path, ref: str, remote: str) -> list[str]:
        """The files ref and remote both change so that git cannot merge them."""
        tree = self.git("merge-tree", "--write-tree", "--name-only", "--no-messages", ref, remote, cwd=checkout)
        return list(dict.fromkeys(tree.stdout.splitlines()[1:])) if tree.returncode == 1 else []

    def unshipped(self, checkout: Path, ref: str, remote: str) -> list[str]:
        """The commits of ref beyond remote whose work origin lacks and that are not settled, each as its sha and subject; none when their work landed on origin."""
        settled = self.settled_commits(checkout)
        unshipped = [line[2:] for line in self.git("cherry", "-v", remote, ref, cwd=checkout).stdout.splitlines() if line.startswith("+ ") and line.split()[1] not in settled]
        return [] if not unshipped or self.landed(checkout, ref, remote) else unshipped

    def landed(self, checkout: Path, ref: str, remote: str) -> bool:
        """Whether origin's line once held every file the carry-only commits touched exactly as the carry ref holds it: their work
        landed on origin, though not as the same commits. A squash merge of the delivered pull request is one commit that git cherry
        never matches; on 8 Dec the carry ref stayed 22 commits apart from origin after their pull requests were squash-merged, and
        every worker's clock-out clashed with it."""
        base = self.git("merge-base", ref, remote, cwd=checkout).stdout.strip()
        if not base:
            return False
        touched = self.git("diff", "--name-only", "--no-renames", base, ref, cwd=checkout).stdout.splitlines()
        # Origin's line is searched from a day before the oldest carry-only commit, not from the merge base: the carry ref takes
        # origin in by merge, so the merge base moves past the pull requests that delivered its older commits (8 Dec: tasks
        # delivered as workspace #513-515 fell out of a base..origin window and the carry ref clashed again).
        oldest = self.git("log", "--format=%ct", "--no-merges", f"{remote}..{ref}", cwd=checkout).stdout.split()
        since = f"--since={int(min(oldest)) - 86400}" if oldest else f"--since={0}"
        origin_log = self.git("log", "--format=%s%n%b", since, remote, cwd=checkout).stdout.lower()
        settled = self.settled_commits(checkout)
        return bool(touched) and all(self.held_on_origin(checkout, ref, remote, since, path) or self.tasks_on_origin(checkout, ref, base, path, origin_log, settled)
                                     for path in touched)

    def tasks_on_origin(self, checkout: Path, ref: str, base: str, path: str, origin_log: str, settled: frozenset[str]) -> bool:
        """Whether every carry-only commit that touched the file is settled, or names its task ("Task 4310: ...") and origin's line
        names that task too: the work was redone or reworked on its way to origin, so the file differs, but it landed. On 8 Dec tasks
        4310 and 7567 reached origin that way and the carry ref stayed apart from origin for hours."""
        # The carry ref's own merges of origin name no task, and one that changed the file beside a carry commit kept it from ever
        # counting as landed (14 Dec: Platform's carry ref clashed with task 9335 settled and its other work on origin).
        commits = [line.split(" ", 1) for line in self.git("log", "--no-merges", "--format=%H %s", f"{base}..{ref}", "--", path, cwd=checkout).stdout.splitlines()]
        tasks = [TASK_SUBJECT.match(subject) for sha, subject in commits if sha not in settled]
        return bool(commits) and all(task and re.search(rf"\btask {task.group(1)}\b", origin_log) for task in tasks)

    def held_on_origin(self, checkout: Path, ref: str, remote: str, since: str, path: str) -> bool:
        wanted = self.blob(checkout, ref, path)
        changes = self.git("rev-list", since, remote, "--", path, cwd=checkout).stdout.split()
        return any(self.blob(checkout, commit, path) == wanted for commit in changes)

    def blob(self, checkout: Path, commit: str, path: str) -> str:
        found = self.git("rev-parse", "-q", "--verify", f"{commit}:{path}", cwd=checkout)
        return found.stdout.strip() if found.returncode == 0 else "absent"

    def taken_in(self, checkout: Path, tip: str) -> str:
        """Move the carry ref forward to a worker's rebased tip, or say why it could not."""
        ref = self.ref(checkout)
        if not self.is_ancestor(checkout, ref, tip):
            return self.moved_under(checkout, ref)
        moved = self.moved(checkout, ref, tip, f"worker merge {tip[:9]}", old=self.rev(checkout, ref))
        return "" if moved.returncode == 0 else (moved.stderr.strip().splitlines() or [f"git refused to move {ref}"])[-1]

    def carry_only(self, checkout: Path) -> list[str]:
        """Each commit of the carry ref whose patch origin's branch lacks, as its sha, subject and files, marked when settled; nothing moves."""
        remote = self.fetched(checkout) or self.origin(checkout)
        ref = self.ref(checkout)
        if not self.is_commit(checkout, ref) or not self.is_commit(checkout, remote):
            return []
        settled = self.settled_commits(checkout)
        lines = []
        for line in self.git("cherry", "-v", remote, ref, cwd=checkout).stdout.splitlines():
            if not line.startswith("+ "):
                continue
            sha, subject = line[2:].split(" ", 1)
            files = self.git("show", "--no-renames", "--name-only", "--format=", sha, cwd=checkout).stdout.split()
            lines.append(f"{sha} {subject}{' [settled]' if sha in settled else ''}\n    {', '.join(files)}")
        return lines

    def moved_under(self, checkout: Path, ref: str) -> str:
        """Why a worker's tip does not hold the carry ref: it holds commits origin lacks and cannot take origin in, so every worker is rebased onto origin; the commits are named for journal carry settle, or the ref simply moved."""
        remote = self.origin(checkout)
        apart = self.is_commit(checkout, remote) and not self.is_ancestor(checkout, ref, remote) and not self.is_ancestor(checkout, remote, ref)
        stuck = self.unshipped(checkout, ref, remote) if apart else []
        if not stuck:
            return f"{ref}, which moved under its branch"
        return f"{ref}, which cannot take in {remote} and holds commits origin lacks: {'; '.join(stuck)}; settle each that origin holds in another form with journal carry settle"

    def moved(self, checkout: Path, ref: str, to: str, reason: str, old: str = "") -> subprocess.CompletedProcess:
        """Move ref to a commit; given the commit the caller read it at, git refuses when another process moved it since, so no merge is lost."""
        return self.git("update-ref", "--create-reflog", "-m", reason, ref, to, *([old] if old else []), cwd=checkout)

    def rev(self, checkout: Path, ref: str) -> str:
        """The commit ref names, or the zero id when it does not exist yet."""
        return self.git("rev-parse", "-q", "--verify", f"{ref}^{{commit}}", cwd=checkout).stdout.strip() or ZERO

    def is_ancestor(self, checkout: Path, ancestor: str, descendant: str) -> bool:
        return self.git("merge-base", "--is-ancestor", ancestor, descendant, cwd=checkout).returncode == 0

    def is_commit(self, checkout: Path, ref: str) -> bool:
        return self.git("rev-parse", "--verify", "-q", f"{ref}^{{commit}}", cwd=checkout).returncode == 0

    @staticmethod
    def git(*argv: str, cwd: Path) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *argv], cwd=cwd, capture_output=True, text=True, timeout=GIT_TIMEOUT_SECONDS)
