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

    def launched(self, card: Message) -> None:
        command = str(self.settings.option(CallsOptions.BOT_COMMAND)).strip()
        if not command:
            return
        line = command.format(call=card.id, meet=shlex.quote(CallCard.meeting_uri(card)))
        subprocess.Popen(shlex.split(line), cwd=self.config.root, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
