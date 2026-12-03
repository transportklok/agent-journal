class RecordedInstalls:
    """The release installer of a story: it records each ref it is asked to install and starts no process."""

    def __init__(self) -> None:
        self.refs: list[str] = []

    def run(self, ref: str, repository: str, reason: str) -> None:
        self.refs.append(ref)
