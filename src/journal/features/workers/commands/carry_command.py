from argparse import Namespace

from journal.config import Config
from journal.console.command import Command
from journal.features.workers.support.carry_branch import CarryBranch
from journal.support.caller import Caller
from journal.support.rejection import Rejection


class CarryCommand(Command):
    """journal carry settle: record a carry-only commit as superseded, so it never ships and never keeps the carry ref from origin."""

    noun = "carry"

    def __init__(self, carry: CarryBranch, config: Config) -> None:
        self.carry, self.config = carry, config

    def arguments(self, verbs) -> None:
        settle = self.verb(verbs, "settle", "record a carry-only commit as superseded, with the reason kept, so the carry ref moves to origin without it")
        settle.add_argument("commit")
        settle.add_argument("--reason", required=True, help="why the commit must never ship, such as the pull request that superseded it")
        settle.add_argument("--repository", default="", help="the folder of an inner repository the commit belongs to; the project's own when not named")

    def settle(self, args: Namespace, caller: Caller) -> int:
        refused = self.carry.settle(self.config.root / args.repository, args.commit, args.reason)
        if refused:
            raise Rejection(refused)
        print(f"{args.commit} is settled as superseded: {args.reason}; the next merge moves the carry ref to origin without it")
        return 0
