from pathlib import Path

from journal.config import Config

BRANCH_PREFIX = "ref: refs/heads/"


class Codebases:
    """The git repositories of the project, its root and each folder at its top that has a repository of its own, by name and branch."""

    def __init__(self, config: Config) -> None:
        self.config = config

    def lines(self) -> list[str]:
        root = self.config.root
        folders = [root, *sorted(path for path in root.iterdir() if path.is_dir() and (path / ".git").exists())]
        return [f"- {folder.name}{self.branch(folder)}" for folder in folders if (folder / ".git").exists()]

    @staticmethod
    def branch(folder: Path) -> str:
        head = folder / ".git" / "HEAD"
        text = head.read_text().strip() if head.is_file() else ""
        return f" on {text.removeprefix(BRANCH_PREFIX)}" if text.startswith(BRANCH_PREFIX) else ""
