from datetime import datetime, timedelta

from journal.features.calls.calls_options import CallsOptions
from journal.features.calls.support.call_bot import CallBot
from journal.features.calls.support.call_card import CallCard
from journal.features.calls.support.call_state import CallState
from journal.features.calls.support.meet_login_expired import MeetLoginExpired
from journal.features.calls.support.meet_spaces import MeetSpaces
from journal.models.message import Message
from journal.repositories.messages import Messages
from journal.repositories.setting_rows import SettingRows
from journal.support.actor import Actor
from journal.support.rejection import Rejection
from journal.support.time_source import TimeSource


class CallStarter:
    """A call for a call request: the call still going on, or a new one whose Meet is created as admin@ once and whose bot is started; a repeat of a request, or a second click while a call goes on, gets the same call."""

    def __init__(self, messages: Messages, spaces: MeetSpaces, bot: CallBot, settings: SettingRows, time_source: TimeSource) -> None:
        self.messages, self.spaces, self.bot, self.settings, self.time_source = messages, spaces, bot, settings, time_source

    def started(self, request: str, actor: Actor) -> Message:
        now = self.time_source.moment()
        since = now - timedelta(hours=self.settings.integer(CallsOptions.OPEN_HOURS))
        card, is_new = self.messages.call_reserved(CallCard.requested(request), tuple(CallState.open()), since, actor)
        if not is_new and self.bot_never_came(card, now):
            self.messages.save(CallCard.moved(card, CallState.ENDED), actor)
            card, is_new = self.messages.call_reserved(CallCard.requested(request), tuple(CallState.open()), since, actor)
        if is_new or (not CallCard.meeting_uri(card) and not CallCard.awaits_creation(card)):
            return self.created(card, actor)
        return card

    def bot_never_came(self, card: Message, now: datetime) -> bool:
        """A call whose Meet is ready but whose bot reported nothing within calls.bot_sign_seconds, so it is no call going on."""
        return CallCard.awaits_bot(card) and now - card.update_time > timedelta(seconds=self.settings.integer(CallsOptions.BOT_SIGN_SECONDS))

    def created(self, card: Message, actor: Actor) -> Message:
        try:
            space = self.spaces.created()
        except MeetLoginExpired as expired:
            return self.messages.save(CallCard.login_expired(card, str(expired)), actor)
        except Rejection as refusal:
            return self.messages.save(CallCard.failed(card, str(refusal)), actor)
        ready = self.messages.save(CallCard.created(card, space, self.bot.configured()), actor)
        self.bot.launched(ready)
        return ready
