from journal.support.option import Option


class CallsOptions:
    RECENT_DAYS = Option("calls.recent_days", "Days a call briefing looks back", "How far back the briefing Journal Voice answers from reaches for finished work and decisions", 2, unit="days")
    MEET_API = Option("calls.meet_api", "Google Meet API address", "Where the journal creates a Meet for a call (spaces.create)", "https://meet.googleapis.com", option_type="text")
    OAUTH_TOKEN_URL = Option("calls.oauth_token_url", "Google OAuth token address", "Where the journal trades the Meet login's refresh token for an access token", "https://oauth2.googleapis.com/token", option_type="text")
    BOT_COMMAND = Option("calls.bot_command", "Command that starts the bot in a call", "Run once a call's Meet exists, with {call} and {meet} filled in, such as sh agent-journal/voice/meet-bot/host/bot.sh {call} {meet}; empty starts no bot", "", option_type="text")
    OPEN_HOURS = Option("calls.open_hours", "Hours a call counts as going on", "A new call request joins the call still going on within this time instead of starting a second", 2, unit="hours")
    BOT_SIGN_SECONDS = Option("calls.bot_sign_seconds", "Seconds a call waits for its bot", "A call whose bot has reported nothing this long after its Meet was made no longer counts as going on, so the next call request starts a new call with a new bot", 120, unit="seconds")
