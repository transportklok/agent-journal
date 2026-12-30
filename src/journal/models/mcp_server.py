from dataclasses import dataclass

from journal.models.model import Model


@dataclass(frozen=True)
class McpServer(Model):
    """An MCP server the project's agents use: how to start or reach it, the key it needs, and its status when last checked."""


    name: str = ""
    title: str = ""
    transport: str = "stdio"
    command: str = ""
    args: tuple[str, ...] = ()
    url: str = ""
    key_var: str = ""
    auth: str = "none"
    state: str = "installed"
    last_error: str = ""

    @classmethod
    def noun(cls) -> str:
        return "MCP server"

    def unchecked(self, state: str) -> "McpServer":
        return self.with_(state=state, last_error="")

    def checked(self, state: str, text: str) -> "McpServer":
        return self.with_(state=state, last_error=text if state == "failed" else "")

    def shape(self) -> dict:
        return self.started_shape() if self.transport == "stdio" else self.reached_shape()

    def started_shape(self) -> dict:
        return {"command": self.command, "args": list(self.args)}

    def reached_shape(self) -> dict:
        return {"type": self.transport, "url": self.url}

    def started_through(self, starter: tuple[str, ...]) -> "McpServer":
        """This server as the agent program starts it: a keyed server through the journal's starter, which gives its process this server's own key."""
        if not self.needs_key:
            return self
        return self.with_(command=starter[0], args=(*starter[1:], self.name, self.key_var, self.command, *self.args))

    @property
    def needs_key(self) -> bool:
        return self.auth == "key"

    def title_words(self) -> str:
        return self.title
