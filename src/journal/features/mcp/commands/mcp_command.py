from argparse import Namespace

from journal.console.command import Command
from journal.support.caller import Caller
from journal.features.mcp.support.mcp_catalogue import McpCatalogue
from journal.features.mcp.support.mcp_installing import McpInstalling
from journal.support.keys import Keys
from journal.repositories.mcp_servers import McpServers


class McpCommand(Command):
    noun = "mcp"

    def __init__(self, servers: McpServers, catalogue: McpCatalogue, keys: Keys, installing: McpInstalling) -> None:
        self.servers, self.catalogue, self.keys, self.installing = servers, catalogue, keys, installing

    def arguments(self, verbs) -> None:
        self.verb(verbs, "list", "the project's MCP servers and how each stands")
        self.verb(verbs, "suggested", "the servers worth adding")
        self.verb(verbs, "install", "add a suggested server by name, write the agents' configuration and restart them").add_argument("name")
        self.verb(verbs, "remove", "take a server out and restart the agents").add_argument("name")
        self.verb(verbs, "check", "ask the agent program how each server stands")

    def list(self, args: Namespace, caller: Caller) -> int:
        for s in self.servers.all():
            print(f"{s.name:<12} {s.state:<11} {s.title}" + (f": {s.last_error}" if s.last_error else ""))
        return 0

    def suggested(self, args: Namespace, caller: Caller) -> int:
        for s in self.catalogue.all():
            print(f"{s.name:<12} {s.title}: {s.subject}" + s.admit)
        return 0

    def install(self, args: Namespace, caller: Caller) -> int:
        server = self.installing.add(self.catalogue.lookup(args.name).server(), caller.actor)
        print(f"installed {server.name}" + (": needs its key, entered in its key field on the MCP page" if server.state == "needs_key" else ""))
        return 0

    def remove(self, args: Namespace, caller: Caller) -> int:
        self.installing.remove(self.servers.lookup(args.name), caller.actor)
        print(f"removed {args.name}")
        return 0

    def check(self, args: Namespace, caller: Caller) -> int:
        for s in self.installing.checked(caller.actor):
            print(f"{s.name:<12} {s.state:<11}" + (f" {s.last_error}" if s.last_error else ""))
        return 0
