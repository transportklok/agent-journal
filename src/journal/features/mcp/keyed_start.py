"""Starts one keyed MCP server with its own key from the journal's keys file in its environment, and nothing else's."""

import json
import os
import sys
from pathlib import Path


def started(argv: list[str]) -> int:
    """Run the server's command with the key stored for this server under its variable; refuse while it has none."""
    keys_file, name, variable, *command = argv
    path = Path(keys_file)
    value = json.loads(path.read_text()).get(name, "") if path.is_file() else ""
    if not value:
        print(f"{name} has no key yet: enter it in its key field on the journal's MCP page", file=sys.stderr)
        return 1
    os.execvpe(command[0], command, {**os.environ, variable: value})


if __name__ == "__main__":
    sys.exit(started(sys.argv[1:]))
