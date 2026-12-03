from journal.db.connection import Connection
from journal.engine.job import Job


class WalCheckpoint(Job):
    """Every few seconds the journal's write-ahead log is moved into the database file, on the job runner's thread, so no write waits on the disk for it."""

    interval_seconds = 5.0

    def __init__(self, connection: Connection) -> None:
        self.connection = connection

    def tick(self, time: float) -> None:
        self.connection.checkpoint()
