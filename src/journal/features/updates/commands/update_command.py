from argparse import Namespace

from journal.console.command import Command
from journal.features.updates.support.hosted_follow import HostedFollow
from journal.features.updates.support.updater import Updater
from journal.repositories.release_messages import ReleaseMessages
from journal.support.caller import Caller

# when a journal a supervisor runs restarts on an update it asked for
SUPERVISED_RESTART = "the journal restarts on it once the install is done, within a few minutes"


class UpdateCommand(Command):
    """journal update: the newest release of this major version installed as Install update does, the journal restarted on it."""

    noun = "update"
    default_verb = "apply"

    def __init__(self, updating: Updater, messages: ReleaseMessages, hosted: HostedFollow) -> None:
        self.updating, self.release_messages, self.hosted = updating, messages, hosted

    def arguments(self, verbs) -> None:
        self.verb(verbs, "apply", "install the newest release of this major version and restart the journal on it")
        self.verb(verbs, "install", "install the newest release of this major version at once, in this process: what journal update does in a project whose journal is not running")
        self.verb(verbs, "check", "say whether a newer release of this major version is out")
        self.verb(verbs, "retry", "install the newest release again after a step of its path failed, starting at that step")
        self.verb(verbs, "close", "keep the version a failed step left running and close the path; it is not tried again on its own")
        follow = self.verb(verbs, "follow", "follow a branch: install its newest commit instead of the releases")
        follow.add_argument("branch", help="the branch's name")
        self.verb(verbs, "unfollow", "follow the releases of this major version again")
        self.verb(verbs, "messages", "the unread messages the releases since the last update carry for the agent; reading them marks them read for the whole project")

    def apply(self, args: Namespace, caller: Caller) -> int:
        self.updating.read()
        running, target = self.updating.label(), self.updating.target()
        self.updating.update_immediately(caller.actor)
        print(f"updating from {running} to {target.label}: {self.hosted.restart_line(running) if self.hosted.is_on() else SUPERVISED_RESTART}")
        return 0

    def install(self, args: Namespace, caller: Caller) -> int:
        self.updating.read()
        previous, target = self.updating.label(), self.updating.target()
        self.updating.install(caller.actor)
        print(f"updated from {previous} to {target.label}: no journal was running, so it was installed here; the next journal command runs on it")
        return 0

    def retry(self, args: Namespace, caller: Caller) -> int:
        self.updating.read()
        self.updating.retry(caller.actor)
        print(f"retrying the update from {self.updating.label()} to {self.updating.target().label}, starting at the step that failed: the journal restarts on each step")
        return 0

    def close(self, args: Namespace, caller: Caller) -> int:
        self.updating.close_path()
        print(f"keeping {self.updating.label()}: the path is closed, and the failed step is not tried again until journal update retry")
        return 0

    def messages(self, args: Namespace, caller: Caller) -> int:
        unread = self.release_messages.unread()
        if not unread:
            print("no release message is unread")
            return 0
        for message in unread:
            print(f"{message.version}: {message.text}")
            self.release_messages.save(message.opened(), caller.actor)
        return 0

    def follow(self, args: Namespace, caller: Caller) -> int:
        self.updating.follow(args.branch, caller.actor)
        self.updating.read()
        print(f"following the branch {args.branch}: {self.updating.line()}")
        return 0

    def unfollow(self, args: Namespace, caller: Caller) -> int:
        self.updating.follow("", caller.actor)
        print("following the releases again")
        return 0

    def check(self, args: Namespace, caller: Caller) -> int:
        self.updating.read()
        print(self.updating.line())
        return 0
