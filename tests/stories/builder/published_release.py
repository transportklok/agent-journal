from journal.support.release import Release
from journal.version import VERSION


class PublishedRelease:
    """The release source of a story: one release newer than the running one, in the same major version, and nothing asked of GitHub."""

    def __init__(self) -> None:
        self.tag = f"v{Release(VERSION).major}.999.0"

    def tags(self, prefix: str) -> list[str]:
        return [self.tag]

    def head_commit(self, address: str, branch: str) -> str:
        return ""
