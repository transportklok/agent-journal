import sys
from pathlib import Path

from journal.config import Config
from journal.providers.providers import Providers
from journal.repositories.mcp_servers import McpServers
from journal.support.keys import Keys

KEYED_START = Path(__file__).resolve().parents[1] / "keyed_start.py"


class ProviderConfig:
    """The project's MCP servers written where each agent program reads them, in the project, by its provider, a keyed server started through the journal's starter so no key is written."""

    def __init__(self, config: Config, servers: McpServers, providers: Providers, keys: Keys) -> None:
        self.config, self.servers, self.providers, self.keys = config, servers, providers, keys

    def write(self) -> list[Path]:
        starter = (sys.executable, "-I", str(KEYED_START), str(self.keys.path))
        servers = [server.started_through(starter) for server in self.servers.all()]
        return [provider.write_mcp(self.config.root, servers) for provider in self.providers.all()]
