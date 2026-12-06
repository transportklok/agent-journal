import os
import shlex
import subprocess

from journal.config import Config
from journal.features.calls.calls_options import CallsOptions
from journal.features.calls.support.call_card import CallCard
from journal.models.message import Message
from journal.repositories.setting_rows import SettingRows


class CallBot:
    """Starts Journal Voice in a call's Meet with the command the setting calls.bot_command names, detached from the journal."""

    def __init__(self, settings: SettingRows, config: Config) -> None:
        self.settings, self.config = settings, config

    def configured(self) -> bool:
        return bool(str(self.settings.option(CallsOptions.BOT_COMMAND)).strip())

    def launched(self, card: Message) -> None:
        if not self.configured():
            return
        command = str(self.settings.option(CallsOptions.BOT_COMMAND)).strip()
        line = command.format(call=card.id, meet=shlex.quote(CallCard.meeting_uri(card)))
        opened = {"CALL_OPENED_AT": f"{card.creation_time.timestamp():.3f}"}
        subprocess.Popen(shlex.split(line), cwd=self.config.root, env={**os.environ, **opened}, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
