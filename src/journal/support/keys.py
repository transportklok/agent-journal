import json

from journal.config import Config
from journal.support.private_folder import PrivateFolder


class Keys:
    """The keys the project's MCP servers sign in with, one per server by its name: in a file in the home folder, outside the project, read only by the starter of the server it belongs to. The journal never records a value."""

    def __init__(self, config: Config) -> None:
        self.path = PrivateFolder(config.root).keys_file()

    def all(self) -> dict[str, str]:
        return json.loads(self.path.read_text()) if self.path.is_file() else {}

    def set(self, name: str, value: str) -> None:
        self.write({**self.all(), name: value})

    def moved_to_servers(self, variables: dict[str, str]) -> None:
        """Give each server, by name, the key stored under its variable when it has none of its own, and drop the keys stored by variable."""
        stored = self.all()
        moved = {name: stored[var] for name, var in variables.items() if name not in stored and var in stored}
        kept = {k: v for k, v in stored.items() if k not in set(variables.values()) - set(variables)}
        if moved or kept != stored:
            self.write({**kept, **moved})

    def write(self, stored: dict[str, str]) -> None:
        PrivateFolder.created(self.path.parent)
        self.path.write_text(json.dumps(stored, indent=2) + "\n")
        self.path.chmod(0o600)

    def drop(self, name: str) -> None:
        stored = {k: v for k, v in self.all().items() if k != name}
        if self.path.is_file():
            self.path.write_text(json.dumps(stored, indent=2) + "\n")

    def has(self, name: str) -> bool:
        return bool(self.all().get(name))
