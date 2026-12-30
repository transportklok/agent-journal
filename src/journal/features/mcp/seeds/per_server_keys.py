from journal.features.mcp.support.provider_config import ProviderConfig
from journal.features.seed import Seed
from journal.repositories.mcp_servers import McpServers
from journal.support.keys import Keys


class PerServerKeys(Seed):
    """At boot, a key kept under its variable name moves to each keyed server that reads it, and the agents' configuration is written anew, so every keyed server starts through the starter with its own key."""

    def __init__(self, servers: McpServers, keys: Keys, config_files: ProviderConfig) -> None:
        self.servers, self.keys, self.config_files = servers, keys, config_files

    def run(self) -> None:
        keyed = {server.name: server.key_var for server in self.servers.all() if server.needs_key}
        if keyed:
            self.keys.moved_to_servers(keyed)
            self.config_files.write()
