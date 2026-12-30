import os
import signal
from pathlib import Path

from journal.support.actor import Actor
from journal.support.caller import ACTOR

PROCESSES = Path("/proc")


class ActorProcesses:
    """The processes on this machine whose environment names an actor, found whatever pid the journal recorded for it, and ended with their process groups."""

    def pids(self, actor: Actor) -> list[int]:
        """Each process started with the actor's variable; one already gone, or one this user may not read, is passed over."""
        marker = f"{ACTOR}={actor.stamp}".encode()
        found = []
        for entry in PROCESSES.glob("[0-9]*"):
            try:
                variables = (entry / "environ").read_bytes().split(b"\0")
            except OSError:
                continue
            if marker in variables:
                found.append(int(entry.name))
        return found

    def ended(self, actor: Actor) -> None:
        """Sends each of the actor's process groups a terminate signal, and a process sharing the journal's own group only to itself."""
        own = os.getpgrp()
        for pid in self.pids(actor):
            try:
                group = os.getpgid(pid)
                if group == own:
                    os.kill(pid, signal.SIGTERM)
                else:
                    os.killpg(group, signal.SIGTERM)
            except ProcessLookupError:
                continue
