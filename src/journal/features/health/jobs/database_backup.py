from datetime import datetime
from pathlib import Path

from journal.support.timeout import Timeout
from journal.config import Config
from journal.engine.job import Job
from journal.features.health.health_options import HealthOptions
from journal.repositories.journal_backup import JournalBackup
from journal.repositories.setting_rows import SettingRows

# the name of a copy this job writes, the moment it was taken in it, and the pattern that finds only those among other files in the folder
COPY_NAME = "journal-%Y%m%d-%H%M%S.db"
COPY_PATTERN = "journal-" + "[0-9]" * 8 + "-" + "[0-9]" * 6 + ".db"


class DatabaseBackup(Job):
    """Once the minutes the setting names have passed since the newest copy, an online copy of the journal's database is written to .journal/backups-watch, as many of the newest left as the setting keeps, so a damaged file loses those minutes at most."""

    interval_seconds = 60.0

    def __init__(self, config: Config, backup: JournalBackup, settings: SettingRows) -> None:
        self.config, self.backup, self.settings = config, backup, settings

    def tick(self, time: float) -> None:
        minutes = self.settings.integer(HealthOptions.BACKUP_MINUTES)
        copies = self.copies()
        if not minutes or (copies and not Timeout.minutes(minutes).started(copies[0].stat().st_mtime).is_elapsed(time)):
            return
        self.folder().mkdir(parents=True, exist_ok=True)
        self.backup.write(self.folder() / datetime.fromtimestamp(time).strftime(COPY_NAME))
        for extra_copy in self.copies()[self.settings.integer(HealthOptions.BACKUP_COUNT):]:
            extra_copy.unlink()

    def folder(self) -> Path:
        return self.config.home / "backups-watch"

    def copies(self) -> list[Path]:
        return sorted(self.folder().glob(COPY_PATTERN), reverse=True)
