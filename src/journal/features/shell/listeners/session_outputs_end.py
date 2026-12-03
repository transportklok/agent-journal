from pathlib import Path

from journal.events.agent.session_ended import SessionEnded
from journal.events.agent_listener import AgentListener
from journal.features.shell.support.output_files import OutputFiles
from journal.repositories.command_outputs import CommandOutputs
from journal.support.actor import Actor

SESSION_END_LINE = "journal: this background command was stopped, the session that started it ended"


class SessionOutputsEnd(AgentListener[SessionEnded]):
    """A session's end stops the commands it still runs in the background and ends its watches, since nobody waits on them any more."""

    def __init__(self, outputs: CommandOutputs) -> None:
        self.outputs = outputs

    def handle(self, event: SessionEnded) -> None:
        for output in self.outputs.session_running(event.session):
            OutputFiles(Path(output.folder)).stop(SESSION_END_LINE)
        for output in self.outputs.watched(event.session):
            self.outputs.save(output.unwatched(), Actor.system())
