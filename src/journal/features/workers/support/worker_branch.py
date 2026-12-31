import re
import os
import json
import shutil
import subprocess
from pathlib import Path

from journal.config import Config
from journal.events.worker_merging import WorkerMerging
from journal.features.workers.support.carry_branch import CarryBranch
from journal.features.workers.support.carry_refusals import CarryRefusals
from journal.features.workers.support.line_pair import LinePair
from journal.features.workers.support.merge_clash import MergeClash
from journal.features.workers.support.worker_repository import PROJECT_FOLDER, WorkerRepository
from journal.models.worker import Worker
from journal.support.listener_queue import ListenerQueue
from journal.support.inner_repositories import InnerRepositories
from journal.support.timed_git import TimedGit
from journal.support.rejection import Rejection
from journal.support.worktree_refs import BASES_REF, DELIVERED_REF, SAVED_REF, TIPS_REF
from journal.support.worktree import Worktree
from journal.support.worktree_failure import WorktreeFailure
from journal.repositories.environments import Environments
from journal.repositories.setting_rows import SettingRows
from journal.sync.team_account import TeamAccount
from journal.features.workers.workers_options import WorkersOptions

GIT_TIMEOUT_SECONDS = 30
PLAIN_FOLDER = re.compile(r"[^A-Za-z0-9._]+")
CHECKOUT_TIMEOUT_SECONDS = 600

BUILD_SECONDS = 600

# what a worker does when its branch clashes with the branch its work merges into
AUTOSTASH = "autostash"
REBASE_STEPS = "fix only the files that clash, keeping both sides' changes and removing every conflict marker; never run git, since the journal adds them and goes on with the rebase when you clock out"
CONFLICT_MARKER = re.compile(r"^(<{7}|>{7}) ", re.MULTILINE)
REBUILD_SUBJECT = "Build the built files again on the project's branch"
# a brief that names the branch its work is on, in its repositories sentence ("Repositories: platform, on feature/payroll-v2")
# after "base:" / "base branch:", or as the branch its PRs go into ("PRs into release/0.7"), gives each inner repository holding
# that branch a checkout of it, which the worker's branch is cut from and its commits are merged into; a branch a brief only
# tells about ("merged on release/0.5") is none
BRIEF_BRANCH = re.compile(r"(?:\brepositories:(?:[^.\n]|\.(?=\w))*?\bon|\bbase(?:\s+branch)?:|\b(?:PRs?|pull\s+requests?)\s+into)\s+`?((?:feature|fix|hotfix|bugfix|release|stage|chore|batch)/[\w.\-/]*[\w-])`?", re.IGNORECASE)
# where one sentence of a brief or a plan's brief ends
SENTENCE_END = re.compile(r"(?<=\.)\s+|\n+")
BASES = "bases"
# where the tip of a base checkout is kept before it moves to origin's line
SAVED_BASES_REF = "refs/journal/saved/bases"
# where Make Env keeps the feature contexts of a checkout, each recording the branch every repository was cut from
FEATURE_CONTEXTS = Path(".environments") / "activations"
CLASHES_BEFORE_GIVING_UP = 5


class WorkerBranch:
    """A worker's worktree and the branch it commits on: what it left there when it ended, and its commits taken into the branch the project is on, or while carry merges are on into that branch's carry ref, which on a shared journal is the branch of the worker's environment's own worktree, never the main checkout's. A project that holds repositories of its own inside it, ignored by its own, gives the worker a worktree of each one recorded on its row, inside its worktree and on the worker's branch; its commits are taken in from every repository or from none. A rebase that clashes only in folders the settings name as built from the sources takes the project's side of them and builds them again. Untracked files are those the branch adds that lie untracked in the checkout, which git refuses to overwrite, never a clash a rebase could mend; the worktree is moved up to the branch its work merges into, in each repository, by the same rebase a merge makes: after a merge its own commits are in the branch already and drop out, before a job it carries them over what others merged meanwhile; the uncommitted edits the rebase's autostash set aside are put back over it with conflicts, and once the markers are gone they are plain uncommitted edits again and the autostash is dropped; git drops from its list a worktree whose folder is missing, so while a launch's worktree under .claude/worktrees is briefly away nothing is pruned and a worker's clean-up never loses it; the checkout's skills its worktree lacks, the untracked and ignored ones a launch's worktree links, are linked into it and kept out of git; the summary says what a worker that ended without clocking out left: commits waiting on its branch unchecked, never taken in by its end."""

    def __init__(self, config: Config, deferred: ListenerQueue, account: TeamAccount, environments: Environments, settings: SettingRows, carry: CarryBranch, refusals: CarryRefusals) -> None:
        self.config, self.deferred, self.account, self.environments, self.settings, self.carry, self.refusals = config, deferred, account, environments, settings, carry, refusals
        self.removed_root = config.home / "removed-worktrees"
        # (checkout, branch) pairs found to hold no such branch, so a brief naming one is not fetched for again and again
        self.missing_bases: set[tuple[Path, str]] = set()

    def name(self, worker: Worker) -> str:
        return f"worker/{worker.id}-{worker.name}".replace(" ", "-")

    def folder(self, worker: Worker) -> Path:
        """The worker's worktree: plain characters only, since tools such as Next.js write the path unescaped into code; a folder made under any older name is found by its recorded git worktree or its number and keeps it."""
        root = self.config.home / "worktrees"
        older = root / f"{worker.id}-{worker.name}".replace(" ", "-")
        plain = root / PLAIN_FOLDER.sub("-", f"{worker.id}-{worker.name}").strip("-")
        if older.exists():
            return older
        if plain.exists():
            return plain
        return self.recorded_folder(worker, root) or plain

    def recorded_folder(self, worker: Worker, root: Path) -> Path | None:
        """The folder git lists a worktree of the worker's branch in, else the one folder under root that starts with the worker's number."""
        branch, checkout = f"refs/heads/{self.name(worker)}", self.checkout(worker) if worker.environment_id else self.config.root
        path = ""
        for line in () if not checkout.is_dir() else self.git("worktree", "list", "--porcelain", cwd=checkout).stdout.splitlines():
            path = line.removeprefix("worktree ") if line.startswith("worktree ") else path
            if line == f"branch {branch}" and Path(path).parent == root and Path(path).is_dir():
                return Path(path)
        numbered = sorted(root.glob(f"{worker.id}-*")) if root.is_dir() else []
        return numbered[0] if len(numbered) == 1 and numbered[0].is_dir() else None

    def place(self, worker: Worker) -> Path:
        return self.folder(worker) if worker.worktree else self.checkout(worker)

    def skills_linked(self, worker: Worker) -> None:
        folder, tree = self.folder(worker), Worktree(self.checkout(worker), self.folder(worker).name)
        missing = [path for path in tree.skills() if not (folder / path).is_symlink() and not (folder / path).exists()]
        if missing:
            tree.excluded(missing)
        for path in missing:
            tree.linked(folder / path, tree.root / path)

    def checkout(self, worker: Worker) -> Path:
        environment = self.environments.find(worker.environment_id)
        tree = Worktree(self.config.root, environment.name)
        if environment.branch == tree.branch and not tree.path.is_dir():
            raise Rejection(f"the worktree of {environment.name} is gone, so workers cannot start: launch {environment.name} again")
        if not self.account.is_joined():
            return self.config.root
        return tree.path if tree.path.is_dir() else self.config.root

    def git(self, *argv: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
        return TimedGit().run(["git", *argv], cwd or self.config.root, GIT_TIMEOUT_SECONDS)

    def checkout_git(self, *argv: str, cwd: Path) -> subprocess.CompletedProcess:
        return TimedGit().run(["git", *argv], cwd, CHECKOUT_TIMEOUT_SECONDS)

    def inner_folders(self) -> tuple[str, ...]:
        return InnerRepositories(self.config.root).names()

    def inner_checkout(self, worker: Worker, name: str) -> Path:
        """The checkout of the inner repository name that the worker's branch is cut from and merged into: the project's own, or a checkout of another branch the journal keeps under its home (bases/<name>/<branch>). A repository the Make Env feature context in the worker's worktree records as cut from another branch, such as a release line, takes that branch first, so a rebase never moves it onto main. A worker whose branch is there already keeps the base it was cut from, whatever its brief says now: a brief is replaced by every later instruction ("The journal restarted while you were at work"), and on 19 Nov such a worker was rebased onto main. A worker not started yet takes the branch its brief names, when this repository holds it and the project's checkout is not on it, made once from the local branch or from origin's; a branch git has out elsewhere already is used where it is."""
        checkout = self.config.root / name
        for branch, commit in self.recorded_bases(worker, name, checkout):
            base = self.base_checkout(checkout, name, branch)
            if base is not None:
                self.line_brought_up(base, commit)
                return base
        own = f"refs/heads/{self.name(worker)}"
        if self.git("rev-parse", "--verify", "-q", own, cwd=checkout).returncode == 0:
            bases = self.config.home / BASES / name
            held = sorted(path for path in bases.iterdir() if (path / ".git").exists()) if bases.is_dir() else []
            tip = self.git("rev-parse", own, cwd=checkout).stdout.strip()
            tips = (self.created_from(checkout, own) or tip, *(moved for moved in self.worktree_tips(self.folder(worker) / name) if moved != tip))
            cut = [(distance, index, base) for index, base in enumerate(held) for tip in tips if (distance := self.cut_distance(tip, base, checkout)) is not None]
            return min(cut)[2] if cut else checkout
        for branch in self.brief_branches(worker.brief or "", name):
            base = self.base_checkout(checkout, name, branch)
            if base is not None:
                return base
        return checkout

    def recorded_bases(self, worker: Worker, name: str, checkout: Path) -> tuple[tuple[str, str], ...]:
        """The branches, each with the commit it was cut at, that the Make Env feature contexts in the worker's worktree record the repository name as cut from, other than the branch its checkout is on; a repository they do not record takes the line paired with one they do."""
        current = self.git("symbolic-ref", "-q", "--short", "HEAD", cwd=checkout).stdout.strip()
        contexts = sorted((self.folder(worker) / FEATURE_CONTEXTS).glob("*.feature.json"))
        entries = [entry for context in contexts for entry in json.loads(context.read_text()).get("repositories", [])]
        own = [(entry.get("base_branch", ""), entry.get("base_commit", "")) for entry in entries if entry.get("path") == name]
        recorded = own or [(paired, "") for entry in entries for paired in self.paired_lines(entry.get("base_branch", ""), name)]
        return tuple(dict.fromkeys((branch, commit) for branch, commit in recorded if branch and branch != current))

    def base_sentences(self, text: str) -> tuple[str, ...]:
        """The sentences of a brief that name the branch its work is on, in the forms a worker's branch is cut from."""
        return tuple(sentence.strip() for sentence in SENTENCE_END.split(text) if BRIEF_BRANCH.search(sentence))

    def brief_branches(self, brief: str, name: str) -> tuple[str, ...]:
        """The branches the brief names as its work's base, and the lines of the repository name paired with them."""
        named = BRIEF_BRANCH.findall(brief)
        return tuple(dict.fromkeys((*named, *(paired for branch in named for paired in self.paired_lines(branch, name)))))

    def paired_lines(self, branch: str, name: str) -> tuple[str, ...]:
        """The lines of the repository name that go with branch, a line of another repository, as the settings pair them."""
        return tuple(line for pair in self.line_pairs() if (line := pair.translated(branch, name)))

    def line_pairs(self) -> tuple[LinePair, ...]:
        return LinePair.parsed(self.settings.texts(WorkersOptions.LINE_PAIRS))

    def cut_tip(self, base: Path, worker: Worker) -> str:
        """Refresh a base from origin before cutting a new worker's branch: a journal-managed base is moved up to origin's tip, and the project's own checkout, left where it is, is cut from origin's tip when it lies behind it."""
        bases = self.config.home / BASES
        managed = base.is_relative_to(bases)
        line = base.relative_to(bases) if managed else base.name
        try:
            remote = self.carry.remote(base)
        except subprocess.CalledProcessError as failed:
            raise WorktreeFailure(worker.name, f"{line}: fetch from origin failed (git exit {failed.returncode})") from failed
        except subprocess.TimeoutExpired as expired:
            raise WorktreeFailure(worker.name, f"{line}: fetch from origin timed out") from expired
        if not remote:
            return "HEAD"
        fetched = self.git("rev-parse", "--verify", f"{remote}^{{commit}}", cwd=base)
        if fetched.returncode != 0:
            raise WorktreeFailure(worker.name, f"{line}: could not read the fetched tip of {remote}")
        tip = fetched.stdout.strip()
        if not managed:
            return tip if self.git("merge-base", "--is-ancestor", "HEAD", tip, cwd=base).returncode == 0 else "HEAD"
        self.line_brought_up(base, tip)
        if self.git("rev-parse", "HEAD", cwd=base).stdout.strip() != tip:
            raise WorktreeFailure(worker.name, f"{line}: could not move to origin at {tip}; check the base for local edits or unshipped commits")
        return tip

    def line_brought_up(self, base: Path, commit: str) -> None:
        """Bring a base checkout the journal keeps that holds no edits up to commit: a fast-forward when its branch lies behind, else a move to it once every commit only the base holds has landed there, its old tip kept under the saved refs. A local release line left behind origin's counted the whole line's progress as the worker's change (task 7035, 4 Dec); the bases of feature/payroll-framework-v2, holding the hand-ins merged there before carry merges, never moved again (task 8031, 9 Dec)."""
        if not commit or not base.is_relative_to(self.config.home / BASES) or self.status_files(base):
            return
        if self.git("merge-base", "--is-ancestor", "HEAD", commit, cwd=base).returncode == 0:
            self.git("merge", "--ff-only", "-q", commit, cwd=base)
        elif not self.carry.unshipped(base, "HEAD", commit):
            tip = self.git("rev-parse", "HEAD", cwd=base).stdout.strip()
            branch = self.git("rev-parse", "--abbrev-ref", "HEAD", cwd=base).stdout.strip()
            if self.git("update-ref", f"{SAVED_BASES_REF}/{branch}/{tip}", tip, cwd=base).returncode == 0:
                self.git("reset", "--keep", "-q", commit, cwd=base)

    def worktree_tips(self, worktree: Path) -> tuple[str, ...]:
        """What the worker's worktree holds, which the worker may have moved off the journal's branch: on 19 Nov workers cut
        their own branches from feature/payroll-framework-v2 there, and every clock-out rebased them onto main, replaying all
        of v2 one clash at a time. A rebase stopped halfway holds the tip it started from."""
        if not (worktree / ".git").exists():
            return ()
        started = worktree / self.git("rev-parse", "--git-path", "rebase-merge/orig-head", cwd=worktree).stdout.strip()
        if started.is_file():
            return (started.read_text().strip(),)
        head = self.git("rev-parse", "-q", "--verify", "HEAD", cwd=worktree).stdout.strip()
        return (head,) if head else ()

    def is_cut_from(self, own: str, base: Path, checkout: Path) -> bool:
        """Whether the worker's branch was cut from the base checkout's branch: where the two meet lies beyond the project's line. A worker cut from the project's checkout before its brief named a branch meets the base inside it, so it keeps merging there and never pours the project's branch into the base. The line is the carry ref and origin's branch as well as the checkout's HEAD, since a checkout's HEAD may lag behind both. A base the project's line has merged since still holds a worker whose branch stands at the point it was cut."""
        fork = self.git("merge-base", own, "HEAD", cwd=base).stdout.strip()
        if not fork:
            return False
        merged = self.carry.holds(checkout, self.git("rev-parse", "HEAD", cwd=base).stdout.strip())
        return not self.carry.holds(checkout, fork) or (merged and fork == self.git("rev-parse", own, cwd=base).stdout.strip())

    def cut_distance(self, own: str, base: Path, checkout: Path) -> tuple[int, int] | None:
        """How many commits the worker's tip lies beyond the base it was cut from, then how many the base has moved past that point, none when it was not cut from that base: of several held bases a tip descends from, the nearest is the one it was cut from, since a newer release line descends from the older."""
        if not self.is_cut_from(own, base, checkout):
            return None
        fork = self.git("merge-base", own, "HEAD", cwd=base).stdout.strip()
        return tuple(int(self.git("rev-list", "--count", span, cwd=base).stdout.strip() or 0) for span in (f"{fork}..{own}", f"{fork}..HEAD"))

    def base_checkout(self, checkout: Path, name: str, branch: str) -> Path | None:
        path = self.config.home / BASES / name / branch.replace("/", "--")
        if (path / ".git").exists() and self.git("symbolic-ref", "-q", "HEAD", cwd=path).stdout.strip() == f"refs/heads/{branch}":
            return path
        if (checkout, branch) in self.missing_bases or not (checkout / ".git").exists():
            return None
        self.worktree_list_pruned(checkout)
        held = self.git("worktree", "list", "--porcelain", cwd=checkout).stdout.split("\n\n")
        out = next((Path(entry.splitlines()[0].removeprefix("worktree ")) for entry in held if f"branch refs/heads/{branch}" in entry.splitlines()), None)
        if out is not None and out.is_dir():
            return out
        if (path / ".git").exists():
            return path
        if self.git("rev-parse", "--verify", "-q", f"refs/heads/{branch}", cwd=checkout).returncode == 0:
            argv: tuple[str, ...] = (str(path), branch)
        else:
            remote = f"refs/remotes/origin/{branch}"
            if self.git("rev-parse", "--verify", "-q", remote, cwd=checkout).returncode != 0:
                try:
                    self.checkout_git("fetch", "-q", "origin", f"+refs/heads/{branch}:{remote}", cwd=checkout)
                except subprocess.TimeoutExpired:
                    pass
            if self.git("rev-parse", "--verify", "-q", remote, cwd=checkout).returncode != 0:
                self.missing_bases.add((checkout, branch))
                return None
            # no --track: a checkout cloned with one branch fetches only it, and git sets no tracking on a ref it fetched by hand
            argv = ("--no-track", "-b", branch, str(path), remote)
        path.parent.mkdir(parents=True, exist_ok=True)
        added = self.checkout_git("worktree", "add", "-q", *argv, cwd=checkout)
        if added.returncode != 0:
            self.missing_bases.add((checkout, branch))
            return None
        return path

    def kept_ref(self, checkout: Path, worker: Worker, root: str) -> str:
        """The ref under root that holds the worker's kept work in the checkout, empty when none does."""
        ref = f"{root}/{self.folder(worker).name}"
        return ref if self.git("rev-parse", "--verify", "-q", f"{ref}^{{commit}}", cwd=checkout).returncode == 0 else ""

    def saved_restored(self, path: Path, worker: Worker) -> bool:
        """Puts the worker's saved uncommitted files back as plain edits in its restored worktree at path, when they were saved on top of the commit it stands on."""
        ref = self.kept_ref(path, worker, SAVED_REF)
        if not ref or self.git("rev-parse", f"{ref}^", cwd=path).stdout.strip() != self.git("rev-parse", "HEAD", cwd=path).stdout.strip():
            return False
        return self.git("read-tree", "--reset", "-u", ref, cwd=path).returncode == 0 and self.git("reset", "-q", cwd=path).returncode == 0

    def brief_folders(self, brief: str) -> tuple[str, ...]:
        """The inner repositories the brief names, those whose line is paired with a base it names, and those the project's skill links point into, so a worker's skills never dangle."""
        folders = self.inner_folders()
        named = tuple(name for name in folders if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", brief, re.IGNORECASE))
        if not named:
            return ()
        paired = tuple(name for name in folders if name not in named and any(self.paired_lines(branch, name) for branch in BRIEF_BRANCH.findall(brief)))
        return tuple(dict.fromkeys((*named, *paired, *self.skill_folders(folders))))

    def skill_folders(self, folders: tuple[str, ...]) -> tuple[str, ...]:
        """The inner repositories the project's skill links resolve into."""
        root = self.config.root.resolve()
        targets = ((root / path).resolve() for path in Worktree(self.config.root, "").skills())
        return tuple(dict.fromkeys(target.relative_to(root).parts[0] for target in targets if target.is_relative_to(root) and target.relative_to(root).parts[0] in folders))

    def repositories(self, worker: Worker) -> list[WorkerRepository]:
        folder = self.folder(worker)
        inner = [WorkerRepository(self.inner_checkout(worker, name), folder / name, Path(name)) for name in worker.repositories]
        return [WorkerRepository(self.checkout(worker), folder, PROJECT_FOLDER), *(repository for repository in inner if not self.is_foreign(repository))]

    def is_foreign(self, repository: WorkerRepository) -> bool:
        """Whether the worker's folder of the repository holds a repository of its own, such as a clone a command made there, rather than a worktree of the checkout."""
        return repository.is_present and self.common_dir(repository.worktree) != self.common_dir(repository.checkout)

    def common_dir(self, folder: Path) -> Path:
        return Path(self.git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=folder).stdout.strip()).resolve()

    def tip(self, repository: WorkerRepository, worker: Worker) -> str:
        head = self.git("rev-parse", "HEAD", cwd=repository.worktree) if repository.is_present else None
        return head.stdout.strip() if head is not None and head.returncode == 0 else self.name(worker)

    def is_commit(self, repository: WorkerRepository, tip: str) -> bool:
        return self.git("rev-parse", "--verify", "-q", f"{tip}^{{commit}}", cwd=repository.checkout).returncode == 0

    def touched(self, worker: Worker) -> tuple[str, ...] | None:
        if not worker.worktree:
            return None
        commit_repositories = [repository for repository in self.repositories(worker) if self.is_commit(repository, self.tip(repository, worker))]
        if not commit_repositories:
            return None
        return tuple(dict.fromkeys(path for repository in commit_repositories for path in self.repository_paths(repository, worker)))

    def repository_paths(self, repository: WorkerRepository, worker: Worker) -> list[str]:
        tip = self.tip(repository, worker)
        changed = self.git("diff", "--name-status", "-M", f"{self.diff_base(repository, worker, tip)}...{tip}", cwd=repository.checkout)
        return [repository.path(path) for line in changed.stdout.splitlines() for path in line.split("\t")[1:]] if changed.returncode == 0 else []

    def diff_base(self, repository: WorkerRepository, worker: Worker, tip: str) -> str:
        """What the worker's change is counted from: the commit its branch was cut at, or the point it forked from the line when that lies further on, a branch cut from a line that moved on since the worker's own branch was made."""
        into = self.into(repository)
        recorded = self.recorded_base(repository, self.name(worker))
        if not recorded:
            return into
        fork = self.git("merge-base", into, tip, cwd=repository.checkout).stdout.strip()
        further = fork not in ("", tip, recorded[0]) and self.git("merge-base", "--is-ancestor", recorded[0], fork, cwd=repository.checkout).returncode == 0
        return fork if further else recorded[0]

    def commits(self, repository: WorkerRepository, worker: Worker) -> list[str]:
        tip = self.tip(repository, worker)
        if not self.is_commit(repository, tip):
            return []
        base = self.recorded_base(repository, self.name(worker))
        finished = self.git("log", "--reverse", "--format=%h %s", tip, "--not", self.into(repository), *base, cwd=repository.checkout)
        if finished.returncode != 0:
            raise Rejection(f"git could not list worker {worker.id}'s commits in {repository.label()}: {(finished.stderr.strip().splitlines() or ['no reason'])[-1]}")
        return [line for line in finished.stdout.splitlines() if line.strip()]

    def unmerged_count(self, worker: Worker) -> int:
        return sum(len(self.commits(repository, worker)) for repository in self.repositories(worker))

    def pending(self, worker: Worker) -> list[WorkerRepository]:
        return [repository for repository in self.repositories(worker) if self.commits(repository, worker)]

    def remaining(self, worker: Worker) -> list[str]:
        return self.uncommitted_files(worker) + self.other_repository_work(worker)

    def uncommitted_files(self, worker: Worker) -> list[str]:
        if not self.folder(worker).is_dir():
            return []
        return [repository.path(file) for repository in self.repositories(worker) if repository.is_present for file in self.status_files(repository.worktree)]

    def other_repository_work(self, worker: Worker) -> list[str]:
        """The work found nowhere else in the worktree's repository folders outside the worker's repositories."""
        folder = self.folder(worker)
        if not folder.is_dir():
            return []
        own = {str(repository.folder) for repository in self.repositories(worker)}
        return [entry for name in self.inner_folders() if name not in own and (folder / name).exists() for entry in self.unsaved(folder / name, name, self.base_tips(worker, name))]

    def base_tips(self, worker: Worker, name: str) -> tuple[str, ...]:
        """The tips of the base checkout a worktree of repository name is cut from, its HEAD and its carry ref: the commits they hold came with the base, so they are not the worker's."""
        checkout = self.inner_checkout(worker, name)
        refs = ("HEAD", self.carry.ref(checkout)) if self.carry.is_on() else ("HEAD",)
        tips = (self.git("rev-parse", "-q", "--verify", f"{ref}^{{commit}}", cwd=checkout).stdout.strip() for ref in refs)
        return tuple(tip for tip in tips if tip)

    def unsaved(self, folder: Path, name: str, held: tuple[str, ...] = ()) -> list[str]:
        """The uncommitted and untracked files of the repository at the folder and its commits on no remote branch and in none of the held tips; the folder itself when git cannot read it as a repository; nothing for an empty folder, an uninitialised submodule."""
        if folder.is_dir() and not (folder / ".git").exists() and not any(folder.iterdir()):
            return []
        if not (folder / ".git").exists() or self.git("rev-parse", "--verify", "-q", "HEAD", cwd=folder).returncode != 0:
            return [f"{name}/"]
        return [f"{name}/{file}" for file in self.status_files(folder)] + [f"{name} commit {commit[:9]}" for commit in self.unpushed(folder, held)]

    def unpushed(self, folder: Path, held: tuple[str, ...] = ()) -> list[str]:
        """The commits of the folder's HEAD that no remote branch holds, nor a remote commit made since that carries the same patch, nor a held tip."""
        held = tuple(tip for tip in held if self.git("cat-file", "-e", f"{tip}^{{commit}}", cwd=folder).returncode == 0)
        log = self.git("log", "--no-merges", "--format=%ct", "HEAD", "--not", "--remotes", *held, cwd=folder)
        if log.returncode:
            raise Rejection(f"git cannot read commits in {folder}: {log.stderr.strip()}")
        dates = [int(date) for date in log.stdout.split()]
        if not dates:
            return []
        own = self.patch_ids(folder, "HEAD", "--not", "--remotes", *held)
        pushed = self.patch_ids(folder, f"--since={min(dates)}", "--remotes", "--not", "HEAD")
        return [commit for patch, commit in own.items() if patch not in pushed]

    def status_files(self, folder: Path) -> list[str]:
        status = self.git("--no-optional-locks", "status", "--porcelain=v1", "-z", cwd=folder)
        if status.returncode:
            raise Rejection(f"git cannot read status in {folder}: {status.stderr.strip()}")
        entries = iter(status.stdout.split("\0"))
        files = []
        for entry in filter(None, entries):
            files.append(entry[3:])
            if entry[0] in "RC":
                next(entries, "")
        return files

    def merge(self, worker: Worker) -> str:
        stopped = self.stopped_rebase(worker)
        if stopped:
            return f"its commits were not taken in, since its worktree is in a rebase stopped on conflicts in {stopped}; the worker fixes them and the journal goes on with the rebase at its clock-out"
        pending = self.pending(worker)
        if not pending:
            return ""
        listings = [(self.heading(repository, worker), self.listing(repository, worker)) for repository in pending]
        refusal = self.refusal(pending, worker)
        if refusal:
            listed = "; ".join(f"{heading}: {listing}" for heading, listing in listings)
            return f"its commits were not taken in, since {refusal}: {listed}; take them in with git merge {self.name(worker)} in each repository"
        return "; ".join(f"{heading} were taken into this branch: {listing}" for heading, listing in listings)

    def heading(self, repository: WorkerRepository, worker: Worker) -> str:
        return f"its {len(self.commits(repository, worker))} commits" + (f" in {repository.folder}" if repository.is_inner else "")

    def listing(self, repository: WorkerRepository, worker: Worker) -> str:
        changed = self.git("diff", "--name-only", f"{self.into(repository)}...{self.tip(repository, worker)}", cwd=repository.checkout).stdout.split()
        return "; ".join(self.commits(repository, worker)) + f" (files: {', '.join(changed[:20])}{', and more' if len(changed) > 20 else ''})"

    def merged_lines(self, worker: Worker) -> int:
        total = 0
        for repository in self.repositories(worker):
            tip = self.tip(repository, worker)
            if not self.is_commit(repository, tip):
                continue
            counted = self.git("diff", "--numstat", f"{self.into(repository)}...{tip}", cwd=repository.checkout).stdout.splitlines()
            total += sum(int(line.split("\t")[0]) for line in counted if line.split("\t")[0].isdigit())
        return total

    def merged_shas(self, worker: Worker) -> tuple[str, ...]:
        shas: list[str] = []
        for repository in self.repositories(worker):
            tip = self.tip(repository, worker)
            if self.is_commit(repository, tip):
                shas.extend(self.git("rev-list", f"{self.into(repository)}..{tip}", cwd=repository.checkout).stdout.split())
        return tuple(shas)

    def merge_commit(self, worker: Worker) -> str:
        self.kept_copied(worker)
        pending = self.pending(worker)
        blocked = self.blocking(pending, worker)
        if blocked:
            raise Rejection(f"worker {worker.id}'s work was not merged: something in the project is in the way\n{blocked}")
        lost = self.lost_deliveries(worker)
        if lost:
            raise Rejection(f"worker {worker.id}'s work was not merged: its branch lost the commits it clocked out with in {', '.join(lost)}")
        merges, clashing = self.merge_pending(pending, worker)
        if clashing:
            raise MergeClash(worker.id, clashing)
        return ", ".join(self.head(repository) for repository in merges)

    def kept_copied(self, worker: Worker) -> None:
        """Copies the ignored folders the settings name as a worker's deliverable from its worktree into the checkout; with none named, it reads nothing."""
        kept = [path for path in (line.strip().rstrip("/") for line in self.settings.texts(WorkersOptions.KEPT_PATHS)) if path]
        if not kept:
            return
        folder, checkout = self.folder(worker), self.checkout(worker)
        for path in kept:
            source, target = folder / path, checkout / path
            if source.is_dir() and source.resolve() != target.resolve():
                shutil.copytree(source, target, symlinks=True, dirs_exist_ok=True)

    def merging_event(self, type_name: type[WorkerMerging], worker: Worker, task_id: int, window_ms: int) -> WorkerMerging:
        return type_name(environment_id=worker.environment_id, worker=worker.id, name=worker.name, task=task_id, branch=self.name(worker), worktree=str(self.folder(worker)), repositories=worker.repositories, files=self.touched(worker) or (), base=self.base(worker), window_ms=window_ms)

    def base(self, worker: Worker) -> str:
        return self.git("rev-parse", "--abbrev-ref", "HEAD", cwd=self.checkout(worker)).stdout.strip()

    def into(self, repository: WorkerRepository) -> str:
        return self.carry.target(repository.checkout)

    def head(self, repository: WorkerRepository) -> str:
        head = self.git("rev-parse", self.into(repository), cwd=repository.checkout).stdout.strip()[:9]
        return f"{repository.folder} {head}" if repository.is_inner else head

    def refusal(self, pending: list[WorkerRepository], worker: Worker) -> str:
        return self.blocking(pending, worker) or self.merge_pending(pending, worker)[1]

    def blocking(self, pending: list[WorkerRepository], worker: Worker) -> str:
        return next((reason for repository in pending if (reason := self.blocked(repository, worker))), "")

    def merge_pending(self, pending: list[WorkerRepository], worker: Worker) -> tuple[list[WorkerRepository], str]:
        for repository in pending:
            clashing = self.rebased(repository, worker)
            if clashing:
                return [], f"rebased onto the branch of {repository.label()} there is a conflict in {clashing}"
        merges = []
        for repository in pending:
            if self.carry.is_on() and self.carry.is_ancestor(repository.checkout, self.tip(repository, worker), self.carry.origin(repository.checkout)):
                continue
            clashing = self.merged(repository, worker)
            if clashing:
                note = f"; {', '.join(merge.label() for merge in merges)} took its commits in already" if merges else ""
                return merges, f"there is a conflict in {clashing}{note}"
            merges.append(repository)
        return merges, ""

    def blocked(self, repository: WorkerRepository, worker: Worker) -> str:
        checkout = repository.checkout
        if self.git("symbolic-ref", "-q", "HEAD", cwd=checkout).returncode != 0:
            return f"{repository.label()} is on no branch, a detached head"
        if not self.git("config", "user.name", cwd=checkout).stdout.strip() or not self.git("config", "user.email", cwd=checkout).stdout.strip():
            return f"git has no user.name and user.email in {repository.label()}, which a merge needs"
        refused = self.refused_patches(repository, worker)
        if refused:
            return refused
        return "" if self.carry.is_on() else self.checkout_blocked(repository, worker)

    def refused_patches(self, repository: WorkerRepository, worker: Worker) -> str:
        """Name the worker's commits that carry the same patch as a commit the project refuses to take in again."""
        refused = [line.split()[0] for line in self.settings.texts(WorkersOptions.REFUSED_COMMITS) if line.strip()]
        known = [sha for sha in refused if self.is_commit(repository, sha)]
        if not known:
            return ""
        banned = self.patch_ids(repository.checkout, "--no-walk", *known)
        held = self.patch_ids(repository.checkout, f"{self.into(repository)}..{self.tip(repository, worker)}")
        hits = [commit[:9] for patch, commit in held.items() if patch in banned]
        if not hits:
            return ""
        return f"{repository.label()} holds {', '.join(hits)}, the same change as a commit the project refuses to take in again ({', '.join(banned[patch][:9] for patch in held if patch in banned)}); rebase the worker so only its own commits remain"

    def patch_ids(self, checkout: Path, *revisions: str) -> dict[str, str]:
        """The stable patch id of each commit the revisions name, mapped to that commit."""
        patches = self.git("log", "-p", "--no-merges", "--format=commit %H", *revisions, cwd=checkout)
        if patches.returncode != 0:
            return {}
        ids = subprocess.run(["git", "patch-id", "--stable"], cwd=checkout, input=patches.stdout, capture_output=True, encoding="utf-8", errors="surrogateescape", timeout=GIT_TIMEOUT_SECONDS)
        return {line.split()[0]: line.split()[1] for line in ids.stdout.splitlines() if len(line.split()) == 2}

    def checkout_blocked(self, repository: WorkerRepository, worker: Worker) -> str:
        checkout, tip = repository.checkout, self.tip(repository, worker)
        held = set(self.held_files(repository, tip))
        touched = set(self.git("diff", "--name-only", f"HEAD...{tip}", cwd=checkout).stdout.split())
        overlap = sorted(repository.path(path) for path in touched & set(self.status_files(checkout)) - held)
        if overlap:
            return f"you have uncommitted changes to files they change: {', '.join(overlap)}"
        lying = self.untracked_files(repository, worker)
        return f"its branch adds {', '.join(lying)}, which lie untracked in {repository.label()}: take them out of its branch (git rm --cached in its worktree, then commit) or move the checkout's copies aside, and merge again" if lying else ""

    def untracked_files(self, repository: WorkerRepository, worker: Worker) -> list[str]:
        """The files the branch adds that lie untracked in the checkout and differ from the branch's; a copy the branch holds byte for byte blocks nothing, since the merge sets it aside."""
        tip = self.tip(repository, worker)
        held = self.held_files(repository, tip)
        return sorted(repository.path(path) for path in self.lying_files(repository, tip) if path not in held)

    def held_files(self, repository: WorkerRepository, tip: str) -> list[str]:
        """The untracked checkout copies of files the branch adds that the branch holds byte for byte."""
        return [path for path in self.lying_files(repository, tip) if self.is_held(repository.checkout, tip, path, repository.checkout / path)]

    def lying_files(self, repository: WorkerRepository, tip: str) -> list[str]:
        added = self.git("diff", "--name-only", "--diff-filter=A", f"HEAD...{tip}", cwd=repository.checkout).stdout.split()
        return self.git("ls-files", "--others", "--exclude-standard", "--", *added, cwd=repository.checkout).stdout.split() if added else []

    def is_held(self, checkout: Path, tip: str, path: str, copy: Path) -> bool:
        """Whether the copy is a plain file with the branch's blob, byte for byte and mode for mode, no checkout filter applied."""
        if copy.is_symlink() or not copy.is_file():
            return False
        hashed = self.git("hash-object", "--no-filters", "--", str(copy), cwd=checkout).stdout.strip()
        mode = "100755" if copy.stat().st_mode & 0o111 else "100644"
        listed = self.git("ls-tree", tip, "--", path, cwd=checkout).stdout.split()
        return bool(hashed) and listed[:3] == [mode, "blob", hashed]

    def held_set_aside(self, repository: WorkerRepository, tip: str, moved: list[tuple[Path, Path]]) -> None:
        """Moves each untracked checkout copy the branch holds byte for byte into the checkout's git folder, recording each move in moved as it is made; one changed meanwhile goes back."""
        aside = Path(self.git("rev-parse", "--absolute-git-dir", cwd=repository.checkout).stdout.strip()) / "journal-held" / tip
        for path in self.held_files(repository, tip):
            place, kept = repository.checkout / path, aside / path
            kept.parent.mkdir(parents=True, exist_ok=True)
            place.rename(kept)
            moved.append((place, kept))
            if not self.is_held(repository.checkout, tip, path, kept):
                kept.rename(place)
                moved.remove((place, kept))

    def held_put_back(self, moved: list[tuple[Path, Path]]) -> None:
        for place, kept in moved:
            if kept.exists() and not place.exists() and not place.is_symlink():
                kept.rename(place)

    def branch_untracked_files(self, worker: Worker) -> list[str]:
        return [path for repository in self.repositories(worker) for path in self.untracked_files(repository, worker)]

    def rebased_onto_branch(self, worker: Worker) -> str:
        if not worker.worktree or not self.folder(worker).is_dir():
            return ""
        for repository in self.repositories(worker):
            clashing = self.rebased(repository, worker)
            if clashing:
                return f"rebased onto the branch of {repository.label()} there is a conflict in {clashing}"
        return ""

    def rebased(self, repository: WorkerRepository, worker: Worker) -> str:
        if self.has_stopped_rebase(repository) and not self.is_rebasing_onto(repository):
            self.git("rebase", "--abort", cwd=repository.worktree)
        if self.has_stopped_rebase(repository) and worker.clashes >= CLASHES_BEFORE_GIVING_UP:
            self.git("rebase", "--abort", cwd=repository.worktree)
            return f"{repository.label()}, whose rebase clashed {worker.clashes} times in a row and was given up; the commits of the project's branch that are not the worker's own are never replayed, so ask for the worker's own commits to be cherry-picked onto the project's branch"
        unresolved = self.continue_rebase(repository) if self.has_stopped_rebase(repository) else ""
        if unresolved:
            return unresolved
        autostash_clash = self.autostash_conflicts(repository) if repository.is_present and self.conflicts(repository.worktree) else ""
        if autostash_clash:
            return autostash_clash
        # a carry ref that cannot take origin in is handed to the orchestrator, never a clash of the worker's own: the worker is rebased onto origin's last fetched tip and its clock-out stands
        refused = self.refusals.refreshed(repository.checkout, worker.environment_id, worker.dispatcher)
        onto = self.carry.origin(repository.checkout) if refused and self.carry.is_commit(repository.checkout, self.carry.origin(repository.checkout)) else self.into(repository)
        head = self.git("rev-parse", onto, cwd=repository.checkout).stdout.strip()
        tip = self.tip(repository, worker)
        if tip == head or (not refused and self.carry.is_ancestor(repository.checkout, head, tip)):
            self.base_recorded(repository, head)
            return ""
        if not repository.is_present:
            return f"{repository.label()}, whose worktree is gone, so its commits cannot be rebased"
        clashing = self.rebase_conflicts(repository, self.git("rebase", "--autostash", *self.own_commits_onto(repository, head), cwd=repository.worktree))
        if clashing:
            return clashing
        self.base_recorded(repository, head)
        return ""

    def base_recorded(self, repository: WorkerRepository, head: str) -> None:
        """Record head as the base the worker's branch now stands on."""
        if not repository.is_present:
            return
        branch = self.git("symbolic-ref", "-q", "--short", "HEAD", cwd=repository.worktree).stdout.strip()
        if branch:
            self.git("update-ref", f"{BASES_REF}/{branch}", head, cwd=repository.worktree)

    def own_commits_onto(self, repository: WorkerRepository, head: str) -> tuple[str, ...]:
        """The rebase arguments that replay only the worker's own commits onto head: those past its recorded base and on no other branch or remote, its own branch and pushed copies aside; with none, the branch just moves onto head."""
        branch = self.git("rev-parse", "--abbrev-ref", "HEAD", cwd=repository.worktree).stdout.strip()
        base = self.recorded_base(repository, branch)
        own = self.git("rev-list", "HEAD", "--not", head, *base, f"--exclude={branch}", "--branches", f"--exclude=*/{branch}", "--remotes", cwd=repository.worktree).stdout.split()
        if not own:
            return ("--onto", head, "HEAD")
        return ("--onto", head, head if self.reaches_past(repository, f"{own[-1]}^", len(own)) else f"{own[-1]}^")

    def reaches_past(self, repository: WorkerRepository, upstream: str, own: int) -> bool:
        """Whether the range from upstream holds more than the worker's own commits: a merge it made brought another line's commits along, which a rebase from upstream would replay one by one."""
        return int(self.git("rev-list", "--count", f"{upstream}..HEAD", cwd=repository.worktree).stdout.strip() or 0) > own

    def recorded_base(self, repository: WorkerRepository, branch: str) -> tuple[str, ...]:
        """The head the worker last rebased onto, or the commit its branch was cut from."""
        recorded = self.git("rev-parse", "--verify", "-q", f"{BASES_REF}/{branch}^{{commit}}", cwd=repository.checkout)
        if recorded.returncode == 0:
            return (recorded.stdout.strip(),)
        cut = self.created_from(repository.checkout, f"refs/heads/{branch}")
        return (cut,) if cut else ()

    def created_from(self, folder: Path, ref: str) -> str:
        """The commit the branch ref was created at, by its oldest reflog entry, or empty when its reflog no longer says."""
        reflog = self.git("reflog", "show", "--format=%H %gs", ref, cwd=folder).stdout.splitlines()
        return next((line.split(" ", 1)[0] for line in reflog[-1:] if line.split(" ", 1)[-1].startswith("branch: Created from")), "")

    def unresolved_conflicts(self, repository: WorkerRepository) -> str:
        return ", ".join(repository.path(path) for path in self.conflicts(repository.worktree).split(", ") if path and self.has_conflict_markers(repository.worktree / path))

    def continue_rebase(self, repository: WorkerRepository) -> str:
        unresolved = self.unresolved_conflicts(repository)
        if unresolved:
            return unresolved
        self.git("add", "-A", cwd=repository.worktree)
        return self.rebase_conflicts(repository, self.git("-c", "core.editor=true", "rebase", "--continue", cwd=repository.worktree))

    def autostash_conflicts(self, repository: WorkerRepository) -> str:
        unresolved = self.unresolved_conflicts(repository)
        if unresolved:
            return unresolved
        self.git("reset", "-q", cwd=repository.worktree)
        if AUTOSTASH in self.git("stash", "list", "-n", "1", cwd=repository.worktree).stdout:
            self.git("stash", "drop", "-q", cwd=repository.worktree)
        return ""

    def rebase_conflicts(self, repository: WorkerRepository, outcome: subprocess.CompletedProcess) -> str:
        folder, rebuilt = repository.worktree, False
        while self.is_automatic_step(folder, outcome):
            rebuilt = rebuilt or bool(self.conflicts(folder))
            outcome = self.project_side(folder) if self.conflicts(folder) else self.git("rebase", "--skip", cwd=folder)
        clashing = self.conflicts(folder)
        if outcome.returncode == 0 and not clashing:
            return self.rebuild(folder) if rebuilt else ""
        if clashing:
            return ", ".join(repository.path(path) for path in clashing.split(", "))
        return f"no file of {repository.label()}, since git failed: {(outcome.stderr.strip().splitlines() or ['no reason'])[0]}"

    def is_automatic_step(self, folder: Path, outcome: subprocess.CompletedProcess) -> bool:
        return outcome.returncode != 0 and self.is_rebasing(folder) and (self.is_built_clash(folder) or self.is_empty_step(folder))

    def stopped_rebase(self, worker: Worker) -> str:
        stopped = [repository for repository in self.repositories(worker) if self.has_stopped_rebase(repository)]
        return ", ".join(repository.path(path) for repository in stopped for path in self.conflicts(repository.worktree).split(", ") if path) or ", ".join(repository.label() for repository in stopped)

    def is_rebasing_onto(self, repository: WorkerRepository) -> bool:
        """Whether the stopped rebase goes onto the branch the worker merges into: one stopped onto main while the worker was cut
        from another base is given up, not carried on."""
        onto = repository.worktree / self.git("rev-parse", "--git-path", "rebase-merge/onto", cwd=repository.worktree).stdout.strip()
        if not onto.is_file():
            return True
        return any(self.git("merge-base", "--is-ancestor", onto.read_text().strip(), target, cwd=repository.checkout).returncode == 0 for target in self.rebase_targets(repository))

    def rebase_targets(self, repository: WorkerRepository) -> tuple[str, ...]:
        """The branch the worker merges into and, with carry merges on, origin's copy of it, which a worker rebases onto while the carry ref cannot take origin in."""
        return (self.into(repository), self.carry.origin(repository.checkout)) if self.carry.is_on() else (self.into(repository),)

    def has_stopped_rebase(self, repository: WorkerRepository) -> bool:
        return repository.is_present and self.is_rebasing(repository.worktree)

    def is_rebasing(self, folder: Path) -> bool:
        return any((folder / self.git("rev-parse", "--git-path", name, cwd=folder).stdout.strip()).exists() for name in ("rebase-merge", "rebase-apply"))

    def is_empty_step(self, folder: Path) -> bool:
        """Whether the stopped pick has nothing left to apply, since the line already holds its change; a pick that stopped with an untouched index for any other reason is no empty step, and skipping it would drop the worker's commit."""
        return not self.conflicts(folder) and self.git("diff", "--cached", "--quiet", cwd=folder).returncode == 0 and self.change_held(folder, "REBASE_HEAD", "HEAD")

    def change_held(self, folder: Path, commit: str, target: str) -> bool:
        """Whether every file the commit changed stands in target exactly as the commit has it."""
        changed = self.git("diff-tree", "--no-commit-id", "--name-only", "-r", "-z", "--root", commit, cwd=folder)
        if changed.returncode != 0:
            return False
        files = [name for name in changed.stdout.split("\0") if name]
        return not files or self.git("diff", "--quiet", target, commit, "--", *files, cwd=folder).returncode == 0

    @staticmethod
    def has_conflict_markers(path: Path) -> bool:
        return path.is_file() and bool(CONFLICT_MARKER.search(path.read_text(errors="replace")))

    def commit_changes(self, worker: Worker, message: str) -> list[tuple[WorkerRepository, str]]:
        """Commit each repository's uncommitted files; the repository and the commit it made."""
        committed = []
        for repository in self.changed_repositories(worker):
            self.git("add", "-A", cwd=repository.worktree)
            if self.git("commit", "-qm", message, cwd=repository.worktree).returncode == 0:
                committed.append((repository, self.git("rev-parse", "HEAD", cwd=repository.worktree).stdout.strip()))
        return committed

    def lost_commits(self, committed: list[tuple[WorkerRepository, str]]) -> list[str]:
        """The commits made from the worker's files that neither its branch nor the line holds any more, each as its repository and sha."""
        return [f"{repository.label()} {sha[:9]}" for repository, sha in committed if not self.commit_kept(repository, sha)]

    def commit_kept(self, repository: WorkerRepository, sha: str) -> bool:
        """Whether the worktree's head holds the commit, as itself, as its rebased copy or as its change."""
        folder = repository.worktree
        if self.git("merge-base", "--is-ancestor", sha, "HEAD", cwd=folder).returncode == 0:
            return True
        cherry = self.git("cherry", "HEAD", sha, cwd=folder).stdout.splitlines()
        return not any(line.startswith("+ ") for line in cherry) or self.change_held(folder, sha, "HEAD")

    def delivered_recorded(self, worker: Worker) -> None:
        """Keep the tip of each repository the worker clocked out with commits in, so the work stays reachable and a merge can tell it lost."""
        for repository in self.pending(worker):
            self.git("update-ref", f"{DELIVERED_REF}/{self.name(worker)}", self.tip(repository, worker), cwd=repository.checkout)

    def lost_deliveries(self, worker: Worker) -> list[str]:
        """The repositories whose branch holds no commit to merge although the worker clocked out with commits there that the line lacks, each with the ref that still holds them."""
        lost = []
        for repository in self.repositories(worker):
            ref = f"{DELIVERED_REF}/{self.name(worker)}"
            delivered = self.git("rev-parse", "-q", "--verify", f"{ref}^{{commit}}", cwd=repository.checkout).stdout.strip()
            if delivered and not self.commits(repository, worker) and any(line.startswith("+ ") for line in self.git("cherry", self.into(repository), delivered, cwd=repository.checkout).stdout.splitlines()):
                lost.append(f"{repository.label()} (its commits are kept as {ref} at {delivered[:9]})")
        return lost

    def changed_repositories(self, worker: Worker) -> list[WorkerRepository]:
        return [repository for repository in self.repositories(worker) if repository.is_present and not self.is_rebasing(repository.worktree) and self.status_files(repository.worktree)]

    def worktree_heads(self, worker: Worker) -> tuple[str, ...]:
        if not worker.worktree or not self.folder(worker).is_dir():
            return ()
        return tuple(self.git("rev-parse", "HEAD", cwd=repository.worktree).stdout.strip() for repository in self.repositories(worker) if repository.is_present)

    def project_heads(self, worker: Worker) -> str:
        return ", ".join(self.head(repository) for repository in self.repositories(worker))

    def built_paths(self) -> tuple[str, ...]:
        lines = self.settings.texts(WorkersOptions.BUILT_PATHS)
        return tuple(path.strip().rstrip("/") + "/" for path in lines if path.strip())

    def is_built_clash(self, folder: Path) -> bool:
        clashing = self.conflicts(folder)
        return bool(clashing) and all(self.is_built(path) for path in clashing.split(", "))

    def is_built(self, path: str) -> bool:
        return bool(self.built_paths()) and path.startswith(self.built_paths())

    def project_side(self, folder: Path) -> subprocess.CompletedProcess:
        for path in self.conflicts(folder).split(", "):
            if self.git("checkout", "--ours", "--", path, cwd=folder).returncode != 0:
                self.git("rm", "-q", "--", path, cwd=folder)
        self.git("add", "-A", "--", *self.built_paths(), cwd=folder)
        return self.git("-c", "core.editor=true", "rebase", "--continue", cwd=folder)

    def rebuild(self, folder: Path) -> str:
        command = str(self.settings.option(WorkersOptions.BUILD_COMMAND)).strip()
        if command and subprocess.run(command, shell=True, cwd=folder, capture_output=True, text=True, timeout=BUILD_SECONDS).returncode != 0:
            return f"the build that makes {', '.join(self.built_paths())} again failed after the merge took the project's side of them"
        self.git("add", "-A", "--", *self.built_paths(), cwd=folder)
        if self.git("diff", "--cached", "--quiet", cwd=folder).returncode != 0:
            self.git("commit", "-qm", REBUILD_SUBJECT, cwd=folder)
        return ""

    def clash_preview(self, worker: Worker) -> str:
        clashing = []
        for repository in self.pending(worker):
            tip = self.tip(repository, worker)
            if not self.is_commit(repository, tip):
                continue
            tree = self.git("merge-tree", "--write-tree", "--name-only", "--no-messages", self.into(repository), tip, cwd=repository.checkout)
            if tree.returncode == 1:
                clashing += [str(repository.path(path)) for path in tree.stdout.split()[1:] if not self.is_built(path)]
        return ", ".join(clashing)

    def merged(self, repository: WorkerRepository, worker: Worker) -> str:
        return self.carry.taken_in(repository.checkout, self.tip(repository, worker)) if self.carry.is_on() else self.checkout_merged(repository, worker)

    def checkout_merged(self, repository: WorkerRepository, worker: Worker) -> str:
        """Merges the worker's tip into the checkout, its held copies set aside for the merge and put back unless the merge stands."""
        tip, moved, clashing = self.tip(repository, worker), [], "the merge did not finish"
        try:
            self.held_set_aside(repository, tip, moved)
            clashing = self.merged_tip(repository, tip)
        finally:
            self.held_settled(moved, clashing)
        return clashing

    def merged_tip(self, repository: WorkerRepository, tip: str) -> str:
        merged = self.git("merge", "--no-edit", tip, cwd=repository.checkout)
        if merged.returncode == 0:
            return ""
        clashing = self.conflicts(repository.checkout) or (merged.stderr.strip().splitlines() or ["git refused"])[-1]
        self.git("merge", "--abort", cwd=repository.checkout)
        return clashing

    def held_settled(self, moved: list[tuple[Path, Path]], clashing: str) -> None:
        if clashing:
            self.held_put_back(moved)
            return
        for _, kept in moved:
            kept.unlink()

    def conflicts(self, folder: Path) -> str:
        return ", ".join(self.git("diff", "--name-only", "--diff-filter=U", cwd=folder).stdout.split())

    def dropped(self, worker: Worker) -> str:
        folder = self.folder(worker)
        if not worker.worktree or not folder.is_dir():
            return ""
        if worker.is_running():
            return f"its worktree {folder} stays while it works"
        leftover = self.remaining(worker)
        if leftover:
            return f"its worktree {folder} stays, since it holds {len(leftover)} uncommitted files or unpushed commits: {', '.join(leftover[:10])}"
        return self.let_go(worker)

    def let_go(self, worker: Worker) -> str:
        """Removes the worker's worktree and branch, whatever it still holds, keeping its last commit as a tip."""
        folder = self.folder(worker)
        self.kept_copied(worker)
        repositories = self.repositories(worker)
        for repository in repositories:
            tip = self.tip(repository, worker)
            kept = self.kept_ref(repository.checkout, worker, TIPS_REF)
            if self.is_commit(repository, tip) and (not kept or self.git("merge-base", "--is-ancestor", kept, tip, cwd=repository.checkout).returncode == 0):
                self.git("update-ref", f"{TIPS_REF}/{folder.name}", tip, cwd=repository.checkout)
        self.removed(folder, self.name(worker), [repository.checkout for repository in repositories])
        return f"its worktree and branch are removed; its last commit is kept as {TIPS_REF}/{folder.name}"

    def removed(self, folder: Path, branch: str, checkouts: list[Path]) -> None:
        self.removed_root.mkdir(parents=True, exist_ok=True)
        os.utime(folder, None)
        folder.rename(self.removed_root / folder.name)
        self.deferred.add(lambda: self.pruned(branch, checkouts))

    def pruned(self, branch: str, checkouts: list[Path]) -> None:
        for checkout in checkouts:
            self.worktree_list_pruned(checkout)
            self.git("branch", "-D", branch, cwd=checkout)
            self.git("update-ref", "-d", f"{BASES_REF}/{branch}", cwd=checkout)
            self.git("update-ref", "-d", f"{DELIVERED_REF}/{branch}", cwd=checkout)

    def worktree_list_pruned(self, checkout: Path) -> None:
        listed = [Path(line.removeprefix("worktree ")) for line in self.git("worktree", "list", "--porcelain", cwd=checkout).stdout.splitlines() if line.startswith("worktree ")]
        if any(path.parent.name == "worktrees" and path.parent.parent.name == ".claude" and not path.exists() for path in listed):
            return
        self.git("worktree", "prune", cwd=checkout)

    def discarded(self, worker: Worker, names: tuple[str, ...]) -> None:
        folder = self.folder(worker)
        if folder.is_dir():
            shutil.rmtree(folder)
        self.pruned(self.name(worker), [self.inner_checkout(worker, name) for name in names] + [self.checkout(worker)])

    def summary(self, worker: Worker) -> str:
        if not worker.worktree:
            return ""
        waiting = "; ".join(f"{self.heading(repository, worker)} wait on its branch, unchecked: {self.listing(repository, worker)}" for repository in self.pending(worker))
        return ". ".join(part for part in (waiting, self.leftover(worker)) if part)

    def leftover(self, worker: Worker) -> str:
        files = self.remaining(worker)
        return f"it left {len(files)} uncommitted files or unpushed commits in its worktree {self.folder(worker)}: {', '.join(files[:10])}" if files else ""


# a removal in its own process at the lowest CPU and disk priority, opening folders closed to their owner first: Python's
# rmtree of a 110 GB worktree in the server held its interpreter and the disk, and the viewer learnt of new chat lines six
# minutes late (3 Dec 23:00 UTC)
IDLE_REMOVAL = ["nice", "-n", "19", "ionice", "-c", "3", "sh", "-c", 'chmod -R u+rwX "$1" 2>/dev/null; rm -rf "$1"', "removal"]


def idly_removed(folder: Path) -> None:
    """Removes the folder in a process of its own at idle priority, and in the server only what that process left."""
    subprocess.run([*IDLE_REMOVAL, str(folder)], capture_output=True)
    if folder.exists():
        shutil.rmtree(folder, onexc=opened_and_removed)


def opened_and_removed(function, path: str, failure: BaseException) -> None:
    """Opens a folder closed to its own owner, as a Docker overlay's work folder in a test stack is (mode 000), and removes
    the path again: such a folder stopped every removal on the hosted journal (2 Dec); any other failure is raised."""
    if not isinstance(failure, PermissionError):
        raise failure
    parent = os.path.dirname(path)
    for closed in (path, parent):
        if os.path.isdir(closed) and not os.path.islink(closed):
            os.chmod(closed, 0o700)
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path, onexc=refused_again)
    else:
        os.unlink(path)


def refused_again(function, path: str, failure: BaseException) -> None:
    raise failure

