from journal.features.calls.calls_options import CallsOptions
from journal.features.calls.commands.call_command import CallCommand
from journal.features.calls.listeners.push_call_acknowledgement import PushCallAcknowledgement
from journal.features.calls.listeners.push_call_answer import PushCallAnswer
from journal.features.feature import Feature


class Calls(Feature):
    name = "calls"
    title = "Calls with Journal Voice"
    help = "Journal Voice answers in a call from a briefing of the journal, and asks the main agent by a message what the briefing does not answer."
    commands = (CallCommand,)
    listeners = (PushCallAnswer, PushCallAcknowledgement)
    options = (CallsOptions.RECENT_DAYS, CallsOptions.MEET_API, CallsOptions.OAUTH_TOKEN_URL, CallsOptions.BOT_COMMAND, CallsOptions.OPEN_HOURS)
