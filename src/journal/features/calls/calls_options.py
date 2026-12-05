from journal.support.option import Option


class CallsOptions:
    RECENT_DAYS = Option("calls.recent_days", "Days a call briefing looks back", "How far back the briefing Journal Voice answers from reaches for finished work and decisions", 2, unit="days")
    MEET_API = Option("calls.meet_api", "Google Meet API address", "Where the journal creates a Meet for a call (spaces.create)", "https://meet.googleapis.com", option_type="text")
    OAUTH_TOKEN_URL = Option("calls.oauth_token_url", "Google OAuth token address", "Where the journal trades the Meet login's refresh token for an access token", "https://oauth2.googleapis.com/token", option_type="text")
