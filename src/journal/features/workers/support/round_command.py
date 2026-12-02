import re
from dataclasses import dataclass

# the read-only measuring commands of the disk round, each optionally piped through counting and sorting filters
MEASURING = re.compile(r"df( -[A-Za-z]+)*( /[\w./-]*)*|docker system df( -v)?|docker ps( -a)?( --format '[^']*')?|docker stats --no-stream( --format '[^']*')?|ls( -[A-Za-z]+)? \.journal/worktrees/?")
FILTER = re.compile(r"sort( -[A-Za-z0-9]+)*|uniq( -c)?|head( -n)?( -?\d+)?|tail( -n)?( -?\d+)?|wc -l")
# the one write a round may make itself: the audit round's mark that it ran
ROUND_MARK = re.compile(r"touch \.workspaces/scratch/audit-last-run")


@dataclass(frozen=True)
class RoundCommand:
    """One part of a shell line, as the orchestrator's disk and audit rounds may run it themselves: a read-only measuring command with its filters, or the audit round's touch of its mark."""

    text: str

    def is_round_step(self) -> bool:
        first, *filters = (segment.strip() for segment in self.text.split("|"))
        if ROUND_MARK.fullmatch(first):
            return not filters
        return bool(MEASURING.fullmatch(first)) and all(FILTER.fullmatch(segment) for segment in filters)
